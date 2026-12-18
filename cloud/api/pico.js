import { picoPost, options } from "../lib/core.js";
export const POST = picoPost;
export const OPTIONS = options;
export const GET = () => Response.json({ ok: true, hint: "POST the Pico's packets here: {\"packets\": [...]}" });
