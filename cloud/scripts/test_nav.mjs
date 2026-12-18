// test_nav.mjs - the browser's navigation rules must give the same answers as laptop/navigator.py.
// The 17 cases are the ones in tests/logic_test.py.
import { decide, CommandFilter, S } from "../public/nav.js";
const D = (name, conf, x1, y1, x2, y2) => ({ name, conf, x1, y1, x2, y2 });
const CASES = [
  ["empty corridor, nothing in range", [], null, true, "FORWARD"],
  ["empty corridor, wall far away", [], 300, true, "FORWARD"],
  ["wall at 40 cm, camera sees nothing", [], 40, true, "STOP"],
  ["person very close but camera says left is free", [D("person", .9, .0, .1, .3, .9)], 45, true, "STOP"],
  ["person close in the center, sides free -> preferred side", [D("person", .9, .40, .2, .60, .9)], 120, true, S.PREFER_SIDE.toUpperCase()],
  ["person center + chair left -> right", [D("person", .9, .40, .2, .60, .9), D("chair", .8, .02, .3, .30, .9)], 95, true, "RIGHT"],
  ["person center + car right -> left", [D("person", .9, .40, .2, .60, .9), D("car", .8, .70, .3, 1.0, .9)], 95, true, "LEFT"],
  ["all three zones blocked", [D("person", .9, .05, .2, .30, .9), D("person", .9, .40, .2, .60, .9), D("bicycle", .9, .70, .3, .98, .9)], 120, true, "STOP"],
  ["far-away person in center (small box) is not an obstacle", [D("person", .9, .45, .40, .55, .60)], 300, true, "FORWARD"],
  ["parked car on the right only", [D("car", .9, .70, .3, 1.0, .95)], 260, true, "FORWARD"],
  ["ultrasonic 120 cm, camera sees a bench on the left -> right", [D("bench", .8, .0, .4, .32, .95)], 120, true, "RIGHT"],
  ["sensor lost: camera-only, center free", [], null, false, "FORWARD"],
  ["sensor lost: camera-only, center blocked, left free", [D("person", .9, .40, .2, .60, .9), D("car", .9, .70, .3, 1.0, .9)], null, false, "LEFT"],
  ["sensor fault value ignored (would be STOP if trusted)", [], 30, false, "FORWARD"],
  ["ignored class (tv) in center does not block", [D("tv", .9, .40, .1, .60, .9)], 300, true, "FORWARD"],
  ["bigger obstacle on left than right -> right", [D("person", .9, .40, .2, .60, .9), D("chair", .8, .02, .55, .30, .9), D("dog", .8, .72, .70, .98, .9)], 100, true, "RIGHT"],
];
let fails = 0;
for (const [name, dets, dist, ok, want] of CASES) {
  const got = decide(dets, dist, ok);
  const good = got.command === want; fails += !good;
  console.log(`${good ? "PASS" : "FAIL"} ${name.padEnd(62)} want ${want.padEnd(7)} got ${got.command} (${got.reason})`);
}
const f = new CommandFilter();
const seq = ["FORWARD", "FORWARD", "LEFT", "FORWARD", "FORWARD", "STOP", "LEFT", "LEFT"].map(c => f.update(c));
const want = [null, "FORWARD", "FORWARD", "FORWARD", "FORWARD", "STOP", "STOP", "LEFT"];
const good = JSON.stringify(seq) === JSON.stringify(want); fails += !good;
console.log(`${good ? "PASS" : "FAIL"} command filter (no flicker, STOP at once) ${JSON.stringify(seq)}`);
console.log(`\nRESULT: ${fails ? "FAIL" : "PASS"} (${CASES.length + 1} cases, ${fails} failed)`);
process.exit(fails ? 1 : 0);
