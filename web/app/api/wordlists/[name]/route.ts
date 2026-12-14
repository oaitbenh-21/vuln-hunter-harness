import { requireSession } from "@/lib/api/auth";
import { ApiError, route } from "@/lib/api/response";
import { getWordlist } from "@/lib/engine/wordlists";

export const dynamic = "force-dynamic";

type Params = { params: Promise<{ name: string }> };

export async function GET(_request: Request, { params }: Params) {
  return route(async () => {
    await requireSession();
    const { name } = await params;
    const wordlist = await getWordlist(decodeURIComponent(name));
    if (!wordlist) throw new ApiError("not_found", "Wordlist not found", 404);
    return wordlist;
  });
}
