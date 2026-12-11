import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { connection } from "next/server";

import { Providers } from "@/components/providers";

import "./globals.css";

const inter = Inter({ variable: "--font-inter", subsets: ["latin"], display: "swap" });

export const metadata: Metadata = {
  title: "JobPilot",
  description: "The few jobs worth your time, every morning.",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  // Dynamic rendering, so each response carries the per-request CSP nonce (src/proxy.ts).
  await connection();
  return (
    <html lang="en" className={`${inter.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col font-sans">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
