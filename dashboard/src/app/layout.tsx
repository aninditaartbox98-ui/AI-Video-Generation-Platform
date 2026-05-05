import type { Metadata, Viewport } from "next";
import "./globals.css";
import { Providers } from "@/components/Providers";
import { ToastProvider } from "@/components/Toast";
import { AppShell } from "@/components/AppShell";
import { TestModeBanner } from "@/components/TestModeBanner";

export const metadata: Metadata = {
  title: "AI Video Generator",
  description: "Turn any topic into a narrated multi-scene video",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body suppressHydrationWarning>
        <Providers>
          <ToastProvider>
            <TestModeBanner />
            <AppShell>{children}</AppShell>
          </ToastProvider>
        </Providers>
      </body>
    </html>
  );
}
