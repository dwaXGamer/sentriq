import type { Metadata } from "next";
import localFont from "next/font/local";
import { headers } from "next/headers";
import "./globals.css";

const head = localFont({ src: "./fonts/Sora.woff2", variable: "--f-head", weight: "100 800" });
const text = localFont({ src: "./fonts/IBMPlexSans.woff2", variable: "--f-text", weight: "100 700" });
const mono = localFont({ src: "./fonts/IBMPlexMono-Medium.woff2", variable: "--f-mono", weight: "500", preload: false });

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3900"),
  title: { default: "Sentriq. Security checks for every business", template: "%s | Sentriq" },
  description: "Sentriq checks your email, website, domain and data protection, then explains in plain words what to fix.",
};

export default async function Root({ children }: { children: React.ReactNode }) {
  const nonce = (await headers()).get("x-nonce") ?? undefined;
  return (
    <html lang="en" className={`${head.variable} ${text.variable} ${mono.variable}`} suppressHydrationWarning>
      <head><script nonce={nonce} suppressHydrationWarning dangerouslySetInnerHTML={{ __html: `try{var t=localStorage.getItem("sentriq-theme");if(t==="dark"||(t==="system"&&matchMedia("(prefers-color-scheme: dark)").matches))document.documentElement.dataset.theme="dark"}catch(e){}` }} /></head>
      <body>{children}</body>
    </html>
  );
}
