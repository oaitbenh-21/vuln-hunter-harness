import { requireMutation, requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { listWordlists, saveWordlist } from "@/lib/engine/wordlists";
import { recordActivity } from "@/lib/engine/activity";
import { wordlistUploadSchema } from "@/lib/schemas";

export const dynamic = "force-dynamic";

export async function GET() {
  return route(async () => {
    await requireSession();
    return { wordlists: await listWordlists() };
  });
}

export async function POST(request: Request) {
  return route(async () => {
    await requireMutation(request);
    const input = wordlistUploadSchema.parse(await request.json());
    const wordlist = await saveWordlist(input.name, input.content);
    await recordActivity({
      actor: "operator",
      action: "wordlist.upload",
      result: "ok",
      metadata: { name: wordlist.name, entries: wordlist.entries },
    });
    return { wordlist };
  });
}
