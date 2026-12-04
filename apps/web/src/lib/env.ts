// Next.js remplace ces accès littéraux dans le bundle envoyé au navigateur.
export const env = {
  appEnv: process.env.NEXT_PUBLIC_APP_ENV ?? "development",
  appUrl: process.env.NEXT_PUBLIC_APP_URL ?? "http://localhost:3000",
  apiUrl: process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000",
};
