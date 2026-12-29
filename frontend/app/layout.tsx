import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TrustShare | Secure File Sharing",
  description:
    "TrustShare is a secure file-sharing platform with encrypted storage, controlled access, organization workspaces and activity monitoring.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}