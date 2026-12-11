import { DigestDetailView } from "@/components/digests/digest-history";

export default async function Page({ params }: { params: Promise<{ digestId: string }> }) {
  const { digestId } = await params;
  return <DigestDetailView digestId={digestId} />;
}
