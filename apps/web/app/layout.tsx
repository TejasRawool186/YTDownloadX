import type { Metadata } from "next";
import { WebShell } from "@/components/WebShell";
import "./globals.css";

export const metadata: Metadata = {
  title: "YTDownloadX",
  icons: {icon:"/deep-dive/submarine-body.png"},
  description: "Interactive pixel-art YouTube video & playlist downloader",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen overflow-x-hidden antialiased">
        <WebShell>{children}</WebShell>{" "}
      </body>
    </html>
  );
}
