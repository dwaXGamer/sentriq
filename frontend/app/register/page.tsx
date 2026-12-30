"use client";
import Link from "next/link";
import { useState } from "react";
import { AuthPage, GoogleLogin } from "@/components/auth";
import { Field, Form, Notice } from "@/components/ui";
import { api } from "@/lib/api";

export default function Register() {
  const [sent, setSent] = useState("");
  if (sent) return <AuthPage title="Check your email"><Notice>We sent a link to {sent}. Open it to confirm your account. It works for 24 hours.</Notice><p className="mt-5 text-soft">Nothing after a few minutes? Look in spam, or <button className="link" onClick={() => api("/auth/resend-verification", "POST", { email: sent }).catch(() => {})}>send it again</button>.</p></AuthPage>;
  return (
    <AuthPage title="Create your account" intro="Check your first domain for free." foot={<>Already have one? <Link className="link" href="/login">Log in</Link></>}>
      <GoogleLogin />
      <Form button="Create account" onSend={async (d) => { await api("/auth/register", "POST", d); setSent(d.email); }}>
        <Field label="Your name" name="name" autoComplete="name" required maxLength={120} />
        <Field label="Work email" name="email" type="email" autoComplete="email" required />
        <Field label="Password" name="password" type="password" autoComplete="new-password" required minLength={12} hint="At least 12 characters. A short sentence works well." />
      </Form>
    </AuthPage>
  );
}
