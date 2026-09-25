import type { Metadata } from "next";
import { APP_NAME } from "@/lib/app";
import "./globals.css";

export const metadata: Metadata = {
  title: APP_NAME,
  description: "A small team's shared task manager, used from the web or from Claude.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // suppressHydrationWarning covers only this element's own attributes, not
    // the tree below it. Extensions such as Dark Reader stamp attributes onto
    // <html> before React hydrates, which would otherwise be reported as a
    // mismatch on every load. Real mismatches inside the app still surface.
    <html lang="en" suppressHydrationWarning>
      <body className="antialiased">{children}</body>
    </html>
  );
}
