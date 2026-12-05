import LoginPage from "@/components/login-page";

export default async function Page({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const resetToken = params.reset_token;
  return (
    <LoginPage
      initialResetToken={typeof resetToken === "string" ? resetToken : ""}
    />
  );
}
