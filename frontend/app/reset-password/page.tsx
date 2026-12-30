"use client";
import Link from "next/link";
import { useState } from "react";
import { AuthPage } from "@/components/auth";
import { Field, Form, Notice } from "@/components/ui";
import { api } from "@/lib/api";
import { useLinkToken } from "@/lib/token";

export default function Reset() {
  const token = useLinkToken();
  const [done, setDone] = useState(false);
  return (
    <AuthPage title="Choose a new password">
      {done ? <><Notice>Password changed. You were logged out everywhere.</Notice><Link className="btn mt-5" href="/login">Log in</Link></> :
        token === null ? <><Notice bad>This link is incomplete.</Notice><p className="mt-5"><Link className="link" href="/forgot-password">Ask for a new link</Link></p></> :
          <Form button="Save password" onSend={async (d) => { await api("/auth/reset-password", "POST", { ...d, token }); setDone(true); }}><Field label="New password" name="password" type="password" autoComplete="new-password" minLength={12} required hint="At least 12 characters." /></Form>}
    </AuthPage>
  );
}
