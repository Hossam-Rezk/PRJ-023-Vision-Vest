import { camPost, options } from "../lib/core.js";
export const POST = camPost;
export const OPTIONS = options;
export const GET = () => Response.json({ ok: true, hint: "POST a JPEG frame (image/jpeg) or {\"packets\": [...]} here" });
