import type { Metadata } from "next";
import { ThemeSync } from "@/components/Theme";
import { APP_NAME } from "@/lib/app";
import { THEME_SCRIPT } from "@/lib/theme";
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
    // It also covers the data-theme the theme script sets before hydration.
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="antialiased">
        <ThemeSync />
        {children}
      </body>
    </html>
  );
}
