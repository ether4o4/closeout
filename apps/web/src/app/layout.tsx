import "@/styles/globals.css";
import type { Metadata, Viewport } from "next";
import AppProvider from "@/components/AppProvider";

export const metadata: Metadata = {
  title: "CLOSEOUT — The Project Completion Engine",
  description: "Know what exists. Know what works. Ship the right thing.",
  manifest: "/manifest.webmanifest",
  appleWebApp: { capable: true, statusBarStyle: "black-translucent", title: "CLOSEOUT" },
  icons: { icon: "/icon-192.png", apple: "/apple-touch-icon.png" },
};

export const viewport: Viewport = {
  themeColor: "#0e1116",
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <AppProvider>{children}</AppProvider>
      </body>
    </html>
  );
}
