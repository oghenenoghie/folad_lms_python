export function NoAccess({ what }: { what: string }) {
  return (
    <p className="rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground">
      You don&apos;t have access to {what}. Ask an administrator to grant the permission.
    </p>
  );
}
