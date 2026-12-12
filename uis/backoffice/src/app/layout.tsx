import type { Metadata } from 'next';
import type { ReactNode } from 'react';
import '../styles.css';
import { BackofficeProviders } from './providers';

export const metadata: Metadata = {
  title: 'Supplier Directory | Brasaland',
  description: 'Brasaland internal supplier directory',
};

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <BackofficeProviders>{children}</BackofficeProviders>
      </body>
    </html>
  );
}
