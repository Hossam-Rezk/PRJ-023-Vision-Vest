# cloud.py - sends the Pico's packets to the Vision Vest cloud dashboard (Vercel) over HTTPS.
#
# This runs NEXT TO the UDP link in net.py: the laptop (start.bat) and the cloud can both listen.
# It is off unless CLOUD_URL is set (in secrets.py, written by `setup.bat wifi`, or in config.py).
#
#   POST https://<your-app>.vercel.app/api/pico?vest=<VEST_ID>   {"packets": [...]}   ->  {"type": "ack", ...}
#
# The buzzer must never wait for the internet, so:
#   - one TLS connection is opened and then kept open (HTTP keep-alive) for every later request;
#   - after the connection is open the socket is non-blocking: poll() sends a request, and a later poll()
#     picks up the answer;
#   - opening the connection (DNS + TCP + TLS handshake, about 0.3-1.5 s) is the only blocking step.
#     It is only started while the buzzer is silent (nothing within WARN_CM), and is retried with a
#     back-off when it fails.
#
# The server certificate is not checked (MicroPython has no certificate store). The data is still
# encrypted. Do not put secrets in the packets.
import time
import json
import socket

try:
    import ssl
except ImportError:          # older MicroPython
    import ussl as ssl

try:
    import secrets
except ImportError:
    secrets = None

EAGAIN = (11, 115, 119)     # EAGAIN / EINPROGRESS / EALREADY on MicroPython and CPython


def _setting(cfg, name, default=None):
    """secrets.py wins when it has the setting at all (CLOUD_URL = "" there means: cloud off)."""
    if secrets is not None and hasattr(secrets, name):
        v = getattr(secrets, name)
    else:
        v = getattr(cfg, name, None)
    return default if v in (None, "") else v


def parse_url(url):
    """'https://host[:port][/base]' -> (tls, host, port, base path without trailing /)."""
    url = url.strip()
    tls = url.startswith("https://")
    rest = url.split("://", 1)[1] if "://" in url else url
    host, _, path = rest.partition("/")
    port = 443 if tls else 80
    if ":" in host:
        host, p = host.split(":", 1)
        port = int(p)
    return tls, host, port, ("/" + path).rstrip("/")


class Cloud:
    def __init__(self, cfg, error=print):
        self.cfg = cfg
        self.error = error                      # net.Link.error: printed and forwarded to the logs
        self.url = _setting(cfg, "CLOUD_URL")
        self.vest = _setting(cfg, "VEST_ID", "vest-1")
        self.enabled = bool(self.url)
        self.every_ms = getattr(cfg, "CLOUD_EVERY_MS", 250)
        self.timeout_ms = getattr(cfg, "CLOUD_TIMEOUT_MS", 4000)
        self.sock = None
        self.rd = None
        self.queue = []
        self.inflight = None                    # packets of the request waiting for its answer
        self.sent_ms = 0
        self.buf = b""
        self.last_ok_ms = None
        self.next_try_ms = 0
        self.backoff_ms = 2000
        self.posts_ok = 0
        self.posts_fail = 0
        self.connects = 0
        if self.enabled:
            self.tls, self.host, self.port, self.base = parse_url(self.url)
            self.path = "%s/api/pico?vest=%s" % (self.base, self.vest)
            if cfg.DEBUG:
                print("Cloud:", ("https://" if self.tls else "http://") + self.host + self.path)

    # ------------------------------------------------------------------ state
    def online(self, now):
        """True when the cloud answered within the last CLOUD_ONLINE_MS."""
        return self.last_ok_ms is not None and time.ticks_diff(now, self.last_ok_ms) < getattr(
            self.cfg, "CLOUD_ONLINE_MS", 5000)

    def add(self, pkt):
        """Queue one packet (the same dict that goes out over UDP)."""
        if not self.enabled:
            return
        self.queue.append(pkt)
        if len(self.queue) > 40:                # cloud unreachable: keep the newest, errors first
            for i, p in enumerate(self.queue):
                if p.get("type") == "dist":
                    self.queue.pop(i)
                    break
            else:
                self.queue.pop(0)

    # ------------------------------------------------------------------ connection
    def close(self):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
        self.sock = None
        self.rd = None
        self.buf = b""
        if self.inflight:                       # put unanswered packets back (newest stay last)
            self.queue = self.inflight + self.queue
            self.inflight = None

    def _connect(self, now, feed):
        self.connects += 1
        s = None
        try:
            feed()
            addr = socket.getaddrinfo(self.host, self.port, 0, socket.SOCK_STREAM)[0][-1]
            feed()
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(3)
            s.connect(addr)
            feed()
            if self.tls:
                try:
                    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                    try:
                        ctx.check_hostname = False   # CPython needs this before CERT_NONE
                    except AttributeError:
                        pass
                    ctx.verify_mode = ssl.CERT_NONE
                    s = ctx.wrap_socket(s, server_hostname=self.host)
                except AttributeError:               # MicroPython before 1.23
                    s = ssl.wrap_socket(s, server_hostname=self.host)
            feed()
            s.setblocking(False)
            self.sock = s
            self.rd = getattr(s, "read", None) or s.recv
            self.buf = b""
            self.backoff_ms = 2000
            if self.cfg.DEBUG:
                print("Cloud: connected to", self.host)
            return True
        except Exception as e:
            if s:
                try:
                    s.close()
                except Exception:
                    pass
            self.next_try_ms = time.ticks_add(now, self.backoff_ms)
            self.backoff_ms = min(self.backoff_ms * 2, 60000)
            self.error("cloud: cannot connect to %s (%s)" % (self.host, e))
            return False

    def _write_all(self, data, feed):
        mv = memoryview(data)
        t0 = time.ticks_ms()
        while len(mv):
            try:
                n = self.sock.write(mv) if hasattr(self.sock, "write") else self.sock.send(mv)
            except OSError as e:
                if _would_block(e):
                    n = None
                else:
                    raise
            if n:
                mv = mv[n:]
            elif time.ticks_diff(time.ticks_ms(), t0) > 1500:
                raise OSError("send timeout")
            else:
                feed()
                time.sleep_ms(2)

    def _send(self, now, feed):
        pkts = self.queue[:20]
        body = json.dumps({"packets": pkts}).encode()
        head = ("POST %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: visionvest-pico/1.0\r\n"
                "Content-Type: application/json\r\nContent-Length: %d\r\nConnection: keep-alive\r\n\r\n"
                % (self.path, self.host, len(body))).encode()
        try:
            self._write_all(head + body, feed)
        except Exception as e:
            self.posts_fail += 1
            self.close()
            if self.cfg.DEBUG:
                print("Cloud: send failed", e)
            return
        self.queue = self.queue[len(pkts):]
        self.inflight = pkts
        self.sent_ms = now

    def _read(self, now):
        """Read what has arrived. Returns the answer's JSON when a whole response is in, else None."""
        for _ in range(4):
            try:
                chunk = self.rd(1024)
            except OSError as e:
                if _would_block(e):
                    break
                raise
            if chunk is None:
                break
            if chunk == b"":
                raise OSError("server closed the connection")
            self.buf += chunk
        return self._parse()

    def _parse(self):
        i = self.buf.find(b"\r\n\r\n")
        if i < 0:
            return None
        head = self.buf[:i].decode()
        lines = head.split("\r\n")
        status = int(lines[0].split(" ")[1])
        hdr = {}
        for ln in lines[1:]:
            k, _, v = ln.partition(":")
            hdr[k.strip().lower()] = v.strip()
        rest = self.buf[i + 4:]
        if hdr.get("transfer-encoding", "").lower() == "chunked":
            body, pos = b"", 0
            while True:
                j = rest.find(b"\r\n", pos)
                if j < 0:
                    return None
                size = int(rest[pos:j].split(b";")[0], 16)
                if size == 0:
                    if rest.find(b"\r\n", j + 2) < 0:
                        return None
                    end = rest.find(b"\r\n", j + 2) + 2
                    break
                if len(rest) < j + 2 + size + 2:
                    return None
                body += rest[j + 2:j + 2 + size]
                pos = j + 2 + size + 2
        else:
            n = int(hdr.get("content-length", "0"))
            if len(rest) < n:
                return None
            body, end = rest[:n], n
        self.buf = rest[end:]
        if hdr.get("connection", "").lower() == "close":
            self.keep = False
        try:
            ans = json.loads(body) if body else {}
        except ValueError:
            ans = {}
        ans["_status"] = status
        return ans

    # ------------------------------------------------------------------ main loop
    def poll(self, now, wifi_up, may_block=True, feed=lambda: None):
        """Call often from the main loop. may_block=False: do not open a new connection now
        (main.py passes False while the buzzer is beeping, so a slow TLS handshake cannot pause it)."""
        if not self.enabled:
            return
        if not wifi_up:
            if self.sock:
                self.close()
            return
        if self.sock is None:
            if not self.queue or not may_block or time.ticks_diff(now, self.next_try_ms) < 0:
                return
            if not self._connect(now, feed):
                return
        self.keep = True
        try:
            if self.inflight is not None:
                ans = self._read(now)
                if ans is not None:
                    self.inflight = None
                    if 200 <= ans["_status"] < 300:
                        self.posts_ok += 1
                        self.last_ok_ms = now
                    else:
                        self.posts_fail += 1
                        self.error("cloud: HTTP %d %s" % (ans["_status"], ans.get("error", "")))
                    if not self.keep:
                        self.close()
                elif time.ticks_diff(now, self.sent_ms) > self.timeout_ms:
                    raise OSError("no answer for %d ms" % self.timeout_ms)
            elif self.queue and time.ticks_diff(now, self.sent_ms) >= self.every_ms:
                self._send(now, feed)
        except Exception as e:
            self.posts_fail += 1
            if self.cfg.DEBUG:
                print("Cloud: connection lost:", e)
            self.close()


def _would_block(e):
    if type(e).__name__ in ("SSLWantReadError", "SSLWantWriteError", "BlockingIOError"):
        return True
    return bool(e.args) and e.args[0] in EAGAIN
