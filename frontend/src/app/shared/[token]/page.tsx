import { Logo } from "@/components/common";
import { apiBase } from "@/services/api";
import { Button } from "@/components/ui/button";

export default async function SharedReport({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return <main className="site-width detail-page"><Logo/><div className="detail-hero"><h1>Shared Signalbase report</h1><p>Choose a download format. The report link expires after the sharing window.</p></div>
    <div className="button-row">{["pdf", "xlsx", "csv"].map(format => <Button asChild key={format}><a href={apiBase + "/shared-reports/" + encodeURIComponent(token) + "/" + format} rel="noreferrer">{format === "xlsx" ? "Excel" : format.toUpperCase()}</a></Button>)}</div></main>;
}
