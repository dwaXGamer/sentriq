"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AuthPage, GoogleLogin } from "@/components/auth";
import { Field, Form, Notice } from "@/components/ui";
import { api } from "@/lib/api";

// What our server says when someone comes back from Google.
const PROBLEM: Record<string, string> = {
  setup: "Login with Google is not switched on yet. It still needs its keys from Google. Use your email for now.",
  busy: "Too many attempts. Please wait a few minutes and try again.",
  cancelled: "You left Google before finishing. Try again, or use your email.",
  expired: "That took too long or was opened in another browser. Please try again.",
  google: "Google could not log you in. Please try again, or use your email.",
  email: "Google cannot confirm that you own this email address. Please use your email and a password.",
  other: "This email is already connected to a different Google account. Use your password instead.",
  closed: "This account is closed. Contact us if you think that is a mistake.",
};

export default function Login() {
  const router = useRouter();
  const [code, setCode] = useState(false), [back, setBack] = useState(false), [problem, setProblem] = useState("");
  const enter = async () => {
    const invite = sessionStorage.getItem("sentriq-invite");
    if (invite) return router.push("/invite");
    const start = await api("/account/preferences").then((p) => p.start as string).catch(() => "overview");
    router.push(start === "overview" ? "/app" : `/app/${start}`);
  };
  useEffect(() => {
    const said = window.location.hash.slice(1);
    if (!said) return;
    window.history.replaceState(null, "", window.location.pathname);
    if (said === "ok") { setBack(true); enter(); }
    else if (said === "code") setCode(true);
    else if (said.startsWith("error=")) setProblem(PROBLEM[said.slice(6)] ?? PROBLEM.google);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  if (back) return <AuthPage title="Welcome" intro="Opening your dashboard.">{null}</AuthPage>;
  if (code) return (
    <AuthPage title="Enter your code" intro="Open your authenticator app to find it." foot="Lost your phone? Use one of your recovery codes instead.">
      <Form key="code" button="Continue" onSend={async (d) => { await api("/auth/mfa/verify", "POST", d); await enter(); }}>
        <Field label="Code from your authenticator app" name="code" autoComplete="one-time-code" required minLength={6} maxLength={20} autoFocus />
      </Form>
    </AuthPage>
  );
  return (
    <AuthPage title="Log in" intro="Welcome back. See how your business is doing." foot={<>New here? <Link className="link" href="/register">Create an account</Link></>}>
      {problem && <div className="mb-5"><Notice bad>{problem}</Notice></div>}
      <GoogleLogin />
      <Form key="login" button="Log in" onSend={async (d) => { const r = await api("/auth/login", "POST", d); if (r.mfa_required) setCode(true); else await enter(); }}>
        <Field label="Email" name="email" type="email" autoComplete="email" required />
        <Field label="Password" name="password" type="password" autoComplete="current-password" required />
        <p className="text-sm"><Link className="link" href="/forgot-password">Forgot your password?</Link></p>
      </Form>
    </AuthPage>
  );
}
