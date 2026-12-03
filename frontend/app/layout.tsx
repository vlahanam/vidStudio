import type { Metadata } from 'next';
import './globals.css';
export const metadata: Metadata = { title: 'VidStudio — Your videos, in one place', description: 'Download, organize and keep the videos you love. YouTube, TikTok, Douyin and Bilibili.' };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="vi" suppressHydrationWarning><body>{children}</body></html>;
}
