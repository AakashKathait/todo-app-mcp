import Consent from "@/components/Consent";

/**
 * Supabase Auth's OAuth server sends Claude's sign-in here (ADR 0001), with an
 * authorization id to approve or deny.
 */
export default async function ConsentPage({
  searchParams,
}: {
  searchParams: Promise<{ authorization_id?: string | string[] }>;
}) {
  const { authorization_id } = await searchParams;

  return (
    <main className="mx-auto max-w-3xl px-5 py-10 sm:py-14">
      <Consent authorizationId={typeof authorization_id === "string" ? authorization_id : ""} />
    </main>
  );
}
