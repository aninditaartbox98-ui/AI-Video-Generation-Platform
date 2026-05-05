"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { AuthProvider } from "@/context/AuthContext";

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 2000,
            // Don't retry on 4xx errors — they won't fix themselves.
            // Only retry once on network/5xx errors.
            retry: (failureCount, error) => {
              const msg = error instanceof Error ? error.message : "";
              // Don't retry auth errors or not-found
              if (msg.includes("401") || msg.includes("403") || msg.includes("404")) {
                return false;
              }
              return failureCount < 1;
            },
            // Surface errors immediately instead of showing loading forever
            retryDelay: 500,
          },
        },
      })
  );

  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>{children}</AuthProvider>
    </QueryClientProvider>
  );
}
