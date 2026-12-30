"use client";
import Link from "next/link";
import { useState } from "react";
import { AuthPage } from "@/components/auth";
import { Field, Form, Notice } from "@/components/ui";
import { api } from "@/lib/api";

export default function Forgot() {
  const [sent, setSent] = useState(false);
  return (
    <AuthPage title="Reset your password" intro={sent ? undefined : "We will email you a link to choose a new one."} foot={<Link className="link" href="/login">Back to log in</Link>}>
      {sent ? <Notice>If that account exists, we sent a link. It works for 1 hour.</Notice> :
        <Form button="Send link" onSend={async (d) => { await api("/auth/forgot-password", "POST", d); setSent(true); }}><Field label="Email" name="email" type="email" autoComplete="email" required /></Form>}
    </AuthPage>
  );
}
