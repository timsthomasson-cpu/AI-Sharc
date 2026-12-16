// AI Sharc — upload point for the PC reader on Tim's laptop (added 2026-12-16, Tim chose this route).
// The laptop's pc_reader.py posts one page read at a time; this function writes it into
// public.pc_page_reads (test database). Re-sending the same run_label + requested_url replaces the row.
//
// Auth: header "x-upload-key" must equal the function secret PC_UPLOAD_KEY (set with
// `supabase secrets set`, never in the repo). Deployed with verify_jwt = false because the laptop has
// no Supabase login; the upload key is the only credential, and it can only add or replace reads.
import { createClient } from "npm:@supabase/supabase-js@2.45.4";

const MAX_HTML = 6_000_000; // characters; the biggest page read so far is about 1.6 MB
const FIELDS = [
  "run_label", "firm_id", "requested_url", "final_url", "url_host", "page_role", "read_at",
  "http_status", "error_code", "error_text", "text_chars", "sha256", "html",
] as const;

function safeEqual(a: string, b: string): boolean {
  if (!a || !b || a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

Deno.serve(async (req: Request) => {
  if (req.method !== "POST") return json(405, { error: "POST only" });
  const want = Deno.env.get("PC_UPLOAD_KEY") ?? "";
  if (!want) return json(500, { error: "upload key not configured" });
  if (!safeEqual(req.headers.get("x-upload-key") ?? "", want)) return json(401, { error: "bad key" });

  let body: Record<string, unknown>;
  try {
    body = await req.json();
  } catch {
    return json(400, { error: "body must be JSON" });
  }
  const row: Record<string, unknown> = {};
  for (const f of FIELDS) if (body[f] !== undefined && body[f] !== "") row[f] = body[f];
  for (const need of ["run_label", "requested_url", "read_at"]) {
    if (typeof row[need] !== "string" || !(row[need] as string).length) return json(400, { error: `${need} missing` });
  }
  if (!/^pc-\d{4}-\d{2}-\d{2}-\d{4}$/.test(row.run_label as string)) return json(400, { error: "bad run_label" });
  if (typeof row.html === "string" && (row.html as string).length > MAX_HTML) return json(413, { error: "page too large" });
  for (const n of ["http_status", "text_chars"]) {
    if (row[n] !== undefined) {
      const v = Number(row[n]);
      if (!Number.isInteger(v)) return json(400, { error: `${n} not an integer` });
      row[n] = v;
    }
  }

  const db = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!, {
    auth: { persistSession: false },
  });
  const { error } = await db.from("pc_page_reads").upsert(row, { onConflict: "run_label,requested_url" });
  if (error) return json(500, { error: error.message });
  return json(200, { ok: true });
});
