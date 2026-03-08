import './globals.css';

export const metadata = {
  title: 'RecieptSplit',
  description: 'RecieptSplit frontend for session and bill splitting'
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
