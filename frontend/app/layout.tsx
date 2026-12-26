import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "知识库",
  description: "基于私有文档的智能问答",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN" className="h-full antialiased">
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
