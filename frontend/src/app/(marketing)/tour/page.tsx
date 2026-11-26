import type { Metadata } from "next";
import { PublicTour } from "@/features/guidance/tour";

export const metadata: Metadata = {
  title: "Product tour", description: "A guided tour of Signalbase setup, public-page audits, AI visibility, credits, reports, and team controls.",
  alternates: { canonical: "/tour" },
};

export default function Page() { return <PublicTour/>; }
