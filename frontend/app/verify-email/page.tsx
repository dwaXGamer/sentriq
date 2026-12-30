"use client";
import Link from "next/link";
import { useState } from "react";
import { AuthPage } from "@/components/auth";
import { Form, Notice } from "@/components/ui";
import { api } from "@/lib/api";
import { useLinkToken } from "@/lib/token";

// A button, not automatic: some mail scanners open links and would use up the token.
export default function Verify() {
  const token = useLinkToken();
  const [done, setDone] = useState(false);
  return (
    <AuthPage title={done ? "Email confirmed" : "Confirm your email"}>
      {done ? <><Notice>Your account is ready.</Notice><Link className="btn mt-5" href="/login">Log in</Link></> :
        token === null ? <Notice bad>This link is incomplete. Open the link from the email again.</Notice> :
          <Form button="Confirm my email" onSend={async () => { await api("/auth/verify-email", "POST", { token }); setDone(true); }}>{null}</Form>}
    </AuthPage>
  );
}
