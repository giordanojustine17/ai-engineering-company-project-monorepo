'use client';

import type { ReactNode } from 'react';
import { AuthProvider } from '../authContext';

export function BackofficeProviders({ children }: { children: ReactNode }) {
  return <AuthProvider>{children}</AuthProvider>;
}
