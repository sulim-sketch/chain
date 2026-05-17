"use client";

// Example dashboard page fetching FastAPI health and item data with React Query.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PlusCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { createItem, fetchHealth, fetchItems } from "@/lib/api";

export default function HomePage() {
  const queryClient = useQueryClient();
  const healthQuery = useQuery({ queryKey: ["health"], queryFn: fetchHealth });
  const itemsQuery = useQuery({ queryKey: ["items"], queryFn: fetchItems });
  const createMutation = useMutation({
    mutationFn: () =>
      createItem({
        name: `Supply-chain note ${new Date().toLocaleTimeString()}`,
        description: "FastAPI CRUD 샘플 데이터입니다.",
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["items"] }),
  });

  const apiError = healthQuery.error?.message ?? itemsQuery.error?.message ?? createMutation.error?.message;

  return (
    <section className="mx-auto grid max-w-6xl gap-6 px-6 py-10">
      <div className="rounded-2xl bg-gradient-to-r from-slate-950 to-blue-900 p-8 text-white shadow-lg">
        <p className="mb-2 text-sm font-semibold text-blue-200">CORE16 TECH STACK</p>
        <h1 className="text-3xl font-bold">Next.js + FastAPI Fullstack Boilerplate</h1>
        <p className="mt-3 max-w-2xl text-sm text-blue-100">
          Docker Compose 한 번으로 프론트엔드, 백엔드, PostgreSQL을 실행하는 모노레포 기본 구조입니다.
        </p>
      </div>

      {apiError ? <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">{apiError}</div> : null}

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Backend Health</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-sm text-muted-foreground">FastAPI `/api/health` 응답</p>
            <pre className="rounded-lg bg-muted p-4 text-sm">
              {healthQuery.isLoading ? "Loading..." : JSON.stringify(healthQuery.data, null, 2)}
            </pre>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Sample CRUD Items</CardTitle>
          </CardHeader>
          <CardContent>
            <Button onClick={() => createMutation.mutate()} disabled={createMutation.isPending}>
              <PlusCircle className="mr-2 h-4 w-4" />
              샘플 Item 생성
            </Button>
            <div className="space-y-2">
              {itemsQuery.isLoading ? <p className="text-sm text-muted-foreground">Loading...</p> : null}
              {itemsQuery.data?.length === 0 ? <p className="text-sm text-muted-foreground">아직 Item이 없습니다.</p> : null}
              {itemsQuery.data?.map((item) => (
                <div key={item.id} className="rounded-lg border bg-white p-3">
                  <div className="font-semibold">{item.name}</div>
                  <div className="text-sm text-muted-foreground">{item.description ?? "No description"}</div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    </section>
  );
}
