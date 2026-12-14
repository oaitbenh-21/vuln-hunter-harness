"use client";

import { Eye, EyeOff, LockKeyhole } from 'lucide-react';
import { useState, type ComponentProps } from 'react';

export function PasswordField(props: ComponentProps<'input'>) {
  const [visible, setVisible] = useState(false);
  const Icon = visible ? EyeOff : Eye;
  return <div className="password">
    <LockKeyhole size={17} aria-hidden/>
    <input {...props} type={visible ? 'text' : 'password'} />
    <button type="button" onClick={() => setVisible(!visible)} aria-label={visible ? 'Hide password' : 'Show password'}>
      <Icon size={18} aria-hidden/>
    </button>
  </div>;
}
