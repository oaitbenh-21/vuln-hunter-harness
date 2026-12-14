import { redirect } from "next/navigation";
import { readSession } from "@/lib/auth/session";
import { isSetupComplete } from "@/lib/auth/store";
import { AppShell } from "@/components/app-shell";

export const dynamic = "force-dynamic";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  if (!(await isSetupComplete())) redirect("/setup");
  const session = await readSession();
  if (!session) redirect("/login");
  return <AppShell>{children}</AppShell>;
}
