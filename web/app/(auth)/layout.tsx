import { readSession } from '@/lib/auth/session';
import { redirect } from 'next/navigation';
import { Brand } from '@/components/brand';
import { ShieldCheck } from 'lucide-react';

// Contours are a static identity motif, independent of assessment telemetry.
function Contours() {
  return <svg className="contours" viewBox="0 0 1440 900" preserveAspectRatio="none" aria-hidden="true">
    {Array.from({length: 88}, (_, i) => {
      const t = i/87;
      const crest = Math.sin(t * Math.PI);
      return <path key={i} opacity={0.08 + 0.36 * crest} d={`M -20 ${390 + 590*t}
        C ${205-95*t} ${410+500*t-325*crest} ${258+80*t} ${742+230*t-280*crest} 610 ${610+420*t}
        S 960 ${480+440*t} 1140 ${416+440*t-190*crest}
        S 1370 ${265+460*t-110*crest} 1460 ${246+430*t}`} />;
    })}
  </svg>;
}

export default async function AuthLayout({ children }: { children: React.ReactNode }) {
  if (await readSession()) redirect('/');
  return <main className="access">
    <Contours/>
    <section className="access-box">
      <Brand/>
      <div className="access-form">{children}</div>
      <p className="access-note"><ShieldCheck size={16} aria-hidden/>Authorized access only. Operator actions are logged.</p>
    </section>
  </main>;
}
