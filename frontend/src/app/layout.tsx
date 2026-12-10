import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI FinanceOS — MSME Money Recovery & Financial Operations",
  description:
    "Unified AI MSME Money Recovery Agent & AI Financial Operations Platform with shared verified ledger.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="font-sans min-h-screen antialiased">{children}</body>
    </html>
  );
}
