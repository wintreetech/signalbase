import type { Metadata } from "next";
import { PricingPage } from "@/features/commerce/pricing";

export const metadata: Metadata = { title: "Pricing", description: "Add pay-as-you-go credits to your Signalbase wallet and estimate the cost of AI visibility tracking." };

export default function Page() { return <PricingPage/>; }
