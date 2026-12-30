"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AuthPage } from "@/components/auth";
import { Field, Form } from "@/components/ui";
import { api } from "@/lib/api";

export default function Login() {
  const router = useRouter();
  const [code, setCode] = useState(false);
  const enter = async () => {
    const invite = sessionStorage.getItem("sentriq-invite");
    if (invite) return router.push("/invite");
    const start = await api("/account/preferences").then((p) => p.start as string).catch(() => "overview");
    router.push(start === "overview" ? "/app" : `/app/${start}`);
  };
  if (code) return (
    <AuthPage title="Enter your code" foot="Lost your phone? Use one of your recovery codes instead.">
      <Form key="code" button="Continue" onSend={async (d) => { await api("/auth/mfa/verify", "POST", d); await enter(); }}>
        <Field label="Code from your authenticator app" name="code" autoComplete="one-time-code" required minLength={6} maxLength={20} autoFocus />
      </Form>
    </AuthPage>
  );
  return (
    <AuthPage title="Log in" foot={<>New here? <Link className="link" href="/register">Create an account</Link></>}>
      <Form key="login" button="Log in" onSend={async (d) => { const r = await api("/auth/login", "POST", d); if (r.mfa_required) setCode(true); else await enter(); }}>
        <Field label="Email" name="email" type="email" autoComplete="email" required />
        <Field label="Password" name="password" type="password" autoComplete="current-password" required />
        <p><Link className="link" href="/forgot-password">Forgot your password?</Link></p>
      </Form>
    </AuthPage>
  );
}
