"""speech.py - offline text-to-speech (pyttsx3) in its own thread, with a cooldown per message.

STOP jumps the queue and clears older messages, so it is never spoken late.
If no speech engine works, messages are only printed and logged (the program keeps running).
"""
import logging
import queue
import threading
import time

log = logging.getLogger("speech")


class Speaker(threading.Thread):
    def __init__(self, s, mute=False):
        super().__init__(daemon=True, name="speech")
        self.s = s
        self.mute = mute
        self.q = queue.Queue()
        self.last_said = {}             # key -> time
        self.spoken = []                # (time, key) - for tests and the window
        self.running = True
        self.engine_ok = False
        self.last_text = ""

    def say(self, key, text=None, force=False):
        """Queue a message unless the same one was said within its cooldown. Returns True if queued."""
        now = time.time()
        cool = self.s.COOLDOWN_S.get(key, 3.0)
        if not force and now - self.last_said.get(key, 0) < cool:
            return False
        self.last_said[key] = now
        text = text or self.s.PHRASES.get(key, key)
        if key == "STOP":               # urgent: drop anything older still waiting
            try:
                while True:
                    self.q.get_nowait()
            except queue.Empty:
                pass
        self.q.put((key, text))
        self.spoken.append((now, key))
        self.last_text = text
        log.info("SAY %-11s %s", key, text)
        return True

    def run(self):
        engine = None
        if not self.mute:
            try:
                try:                                    # Windows: the speech engine needs COM in this thread
                    import comtypes
                    comtypes.CoInitialize()
                except Exception:
                    pass
                import pyttsx3
                engine = pyttsx3.init()
                engine.setProperty("rate", self.s.SPEECH_RATE)
                engine.setProperty("volume", self.s.SPEECH_VOLUME)
                self.engine_ok = True
            except Exception as e:
                log.warning("no speech engine (%s): messages are printed only", e)
        while self.running:
            try:
                key, text = self.q.get(timeout=0.5)
            except queue.Empty:
                continue
            if engine is None or self.mute:     # mute can be switched on and off from the web dashboard
                print(">>", text)
                continue
            try:
                engine.say(text)
                engine.runAndWait()
            except Exception as e:
                log.warning("speech failed: %s", e)

    def stop(self):
        self.running = False
