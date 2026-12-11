import { MatchDetail } from "@/components/matches/match-detail";

export default async function Page({ params }: { params: Promise<{ matchId: string }> }) {
  const { matchId } = await params;
  return <MatchDetail matchId={matchId} />;
}
