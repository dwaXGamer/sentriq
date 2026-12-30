import Link from "next/link";
import type { ReactNode } from "react";

export function AuthPage({ title, children, foot }: { title: string; children: ReactNode; foot?: ReactNode }) {
  return (
    <main className="grid min-h-dvh lg:grid-cols-[2fr_3fr]">
      <div className="relative isolate flex flex-col justify-between bg-midnight p-6 text-white lg:p-12"><img src="/photos/lighthouse-tall.webp" alt="" className="absolute inset-0 -z-10 hidden h-full w-full object-cover object-bottom lg:block" /><div className="absolute inset-0 -z-10 hidden bg-gradient-to-b from-midnight/80 via-midnight/30 to-midnight/80 lg:block" />
        <Link href="/" className="w-fit"><img src="/logo-reversed.svg" alt="Sentriq home" className="h-10 lg:h-12" /></Link>
        <p className="hidden font-head text-2xl font-semibold lg:block">Always aware. Always protected.</p>
      </div>
      <div className="grid items-start p-6 pt-12 lg:place-items-center lg:p-12"><div className="w-full max-w-md"><h1 className="mb-7">{title}</h1>{children}{foot && <div className="mt-6 text-soft">{foot}</div>}</div></div>
    </main>
  );
}
