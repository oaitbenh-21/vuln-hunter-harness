import { readSession } from "@/lib/auth/session";
import { listAssessments } from "@/lib/engine/assessments";
import { listActivity } from "@/lib/engine/activity";

export const dynamic = "force-dynamic";

const INTERVAL_MS = 3000;

function fingerprint(assessments: Awaited<ReturnType<typeof listAssessments>>, activityCount: number): string {
  return (
    assessments.map((a) => [a.id, a.status, a.exitCode, a.summary].join("\u0001")).join("\u0002") +
    `|${activityCount}`
  );
}

export async function GET(request: Request) {
  const session = await readSession();
  if (!session) {
    return new Response("unauthorized", { status: 401, headers: { "Cache-Control": "no-store" } });
  }

  const encoder = new TextEncoder();
  let closed = false;
  request.signal.addEventListener("abort", () => {
    closed = true;
  });

  const stream = new ReadableStream({
    async start(controller) {
      const send = (event: string, data: unknown) => {
        if (closed) return;
        try {
          controller.enqueue(encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
        } catch {
          closed = true;
        }
      };

      controller.enqueue(encoder.encode(`retry: ${INTERVAL_MS}\n\n`));

      let last = "";
      while (!closed) {
        try {
          const [assessments, activity] = await Promise.all([listAssessments(), listActivity(30)]);
          const fp = fingerprint(assessments, activity.length);
          if (fp !== last) {
            last = fp;
            send("snapshot", {
              fingerprint: fp,
              generatedAt: new Date().toISOString(),
              assessments,
              activity: activity.slice(0, 15),
            });
          } else {
            send("heartbeat", { generatedAt: new Date().toISOString() });
          }
        } catch (error) {
          send("error", { message: error instanceof Error ? error.message : "sync failed" });
        }
        await new Promise((resolve) => setTimeout(resolve, INTERVAL_MS));
      }
    },
    cancel() {
      closed = true;
    },
  });

  return new Response(stream, {
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
    },
  });
}
