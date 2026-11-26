import { Suspense } from "react";
import { AuthForm } from "@/features/auth/auth-form";
import { Loading } from "@/components/common";

export default function Page() {
  return <Suspense fallback={<Loading/>}><AuthForm mode="forgot-password"/></Suspense>;
}
