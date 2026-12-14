import { requireMutation, requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { getSettings, updateSettings } from "@/lib/engine/settings";
import { settingsUpdateSchema } from "@/lib/schemas";
import { redactObject } from '@/lib/engine/redact';

export const dynamic = "force-dynamic";

export async function GET() {
  return route(async () => {
    await requireSession();
    return redactObject(await getSettings());
  });
}

export async function PATCH(request: Request) {
  return route(async () => {
    const session = await requireMutation(request);
    const input = settingsUpdateSchema.parse(await request.json());
    const config = await updateSettings(input, session.payload.sub);
    return { config: redactObject(config) };
  });
}
