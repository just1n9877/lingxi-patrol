import type { Metadata } from 'next';
import { ClientLayout } from '@/components/ClientLayout';
import './globals.css';

export const metadata: Metadata = {
  title: {
    default: '灵犀巡防 | 智慧园区智能巡防平台',
    template: '%s | 灵犀巡防',
  },
  description: '灵犀巡防 — 智慧园区智能巡防与安防管理平台',
  keywords: ['灵犀巡防', '智慧园区', '智能巡防', '安防', '监控系统', '人脸识别', '告警管理'],
  authors: [{ name: '灵犀巡防' }],
  robots: {
    index: false,
    follow: false,
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN" suppressHydrationWarning>
      <body className="antialiased" suppressHydrationWarning>
        <ClientLayout>
          {children}
        </ClientLayout>
      </body>
    </html>
  );
}
