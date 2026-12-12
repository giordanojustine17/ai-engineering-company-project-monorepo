'use client';

import App from '../App';
import { ProtectedPage } from './ProtectedPage';

export default function HomePage() {
  return <ProtectedPage><App /></ProtectedPage>;
}
