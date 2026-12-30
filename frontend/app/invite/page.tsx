"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { AuthPage } from "@/components/auth";
import { Form, Notice } from "@/components/ui";
import { api, orgId, useApi } from "@/lib/api";
import { useLinkToken } from "@/lib/token";

export default function Invite() {
  const router = useRouter(), hash = useLinkToken();
  const me = useApi("/auth/me");
  useEffect(() => { if (hash) sessionStorage.setItem("sentriq-invite", hash); }, [hash]);
  if (hash === undefined || (!me.data && !me.error)) return <AuthPage title="Join your team">{null}</AuthPage>;
  const token = hash ?? sessionStorage.getItem("sentriq-invite");
  return (
    <AuthPage title="Join your team">
      {!token ? <Notice bad>This link is incomplete. Open it from the email again.</Notice> :
        me.error ? <><p>Log in with the email address that was invited. If you are new, create an account first, then open the invitation again.</p><div className="mt-5 flex flex-wrap gap-3"><Link className="btn" href="/login">Log in</Link><Link className="btn2" href="/register">Create account</Link></div></> :
          <Form button="Join" onSend={async () => { const r = await api("/invitations/accept", "POST", { token }); sessionStorage.removeItem("sentriq-invite"); orgId.set(r.organisation_id); router.push("/app"); }}><p>You are logged in as {me.data.email}.</p></Form>}
    </AuthPage>
  );
}
