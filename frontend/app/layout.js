import './globals.css';

export const metadata = {
  title: 'Milestone 1 Basic CRUD',
  description: 'Milestone 1 frontend for session and bill CRUD'
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
