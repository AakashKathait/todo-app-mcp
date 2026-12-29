import { redirect } from "next/navigation";

export default async function Home() {
  if (process.env.NEXT_PUBLIC_GUEST_ONLY === "true") redirect("/demo");
  const { default: App } = await import("@/components/App");
  return <App />;
}
