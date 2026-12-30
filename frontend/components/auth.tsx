"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import { useApi } from "@/lib/api";

/** Every way in shares one scene: the lighthouse, with a frosted card beside it. Always dark, so it matches the photo. */
export function AuthPage({ title, intro, children, foot }: { title: string; intro?: ReactNode; children: ReactNode; foot?: ReactNode }) {
  return (
    <div data-theme="dark" className="relative isolate flex min-h-dvh flex-col bg-midnight text-ink">
      <div className="fixed inset-0 -z-10"><img src="/photos/lighthouse.webp" alt="" className="h-full w-full object-cover object-[67%_100%]" /><div className="auth-shade absolute inset-0" /></div>
      <header className="px-5 pt-6 sm:px-10 lg:px-[7vw] lg:pt-9"><Link href="/" className="block w-fit"><img src="/logo-reversed.svg" alt="Sentriq home" className="h-10 lg:h-11" /></Link></header>
      <main className="flex flex-1 items-center px-5 py-8 sm:px-10 lg:px-[7vw]">
        <div className="glass rise mx-auto w-full max-w-[27.5rem] rounded-3xl p-6 sm:p-9 lg:mx-0">
          <h1 className="text-[1.9rem]">{title}</h1>
          {intro && <p className="mt-2 text-soft">{intro}</p>}
          <div className="mt-7 [&_form>button]:w-full">{children}</div>
          {foot && <div className="mt-7 border-t border-white/15 pt-5 text-soft">{foot}</div>}
        </div>
      </main>
      <p className="pointer-events-none absolute bottom-7 right-[7vw] hidden font-head text-xl font-semibold text-white lg:block">Always aware. Always protected.</p>
    </div>
  );
}

const G = () => (
  <svg viewBox="0 0 48 48" className="size-5" aria-hidden="true">
    <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
    <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
    <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
    <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
  </svg>
);

/** A plain link to our own server, which sends the visitor on to Google. No Google code runs on our pages. */
export function GoogleLogin() {
  const { data } = useApi<{ google: boolean }>("/auth/options");
  if (data && !data.google) return null;
  return <>
    <a href="/api/v1/auth/google/start" className="flex min-h-12 items-center justify-center gap-3 rounded-lg border border-[#747775] bg-white px-4 font-medium text-[#1f1f1f] hover:bg-[#eef3f6]"><G />Continue with Google</a>
    <p className="my-6 flex items-center gap-4 text-sm text-soft before:h-px before:flex-1 before:bg-white/20 after:h-px after:flex-1 after:bg-white/20">or use your email</p>
  </>;
}
