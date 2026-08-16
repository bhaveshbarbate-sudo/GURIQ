export const dynamic = "force-dynamic";

export async function GET() {
  // The frontend has no direct database dependency; the FastAPI backend owns
  // all persistence. Report the frontend process as healthy.
  return Response.json({ ok: true });
}
