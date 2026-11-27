"use client";

import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { FileText, Loader2, Pencil, Plus, Search, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { Field, NativeSelect } from "@/components/select-field";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { EmptyState, ErrorState, LoadingBlock, PageHeader, Pill } from "@/components/ui-extras";
import { api, buildQuery, errorMessage } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { useApi, useDebounced } from "@/lib/hooks";
import type { Debt, Page, PersonalNote, Transaction } from "@/lib/types";

const noteSchema = z.object({
  title: z.string().trim().min(1, "Add a title").max(180),
  content: z.string().trim().min(1, "Write a note"),
  label: z.string().max(80).optional(),
  transaction_id: z.string().optional(),
  debt_id: z.string().optional(),
});
type NoteValues = z.infer<typeof noteSchema>;
const PAGE_SIZE = 20;

export default function NotesPage() {
  const [search, setSearch] = useState("");
  const [label, setLabel] = useState("");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<PersonalNote | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<PersonalNote | null>(null);
  const debouncedSearch = useDebounced(search, 300);
  const path = useMemo(() => `/notes${buildQuery({ page, page_size: PAGE_SIZE, search: debouncedSearch || undefined, label: label || undefined })}`, [page, debouncedSearch, label]);
  const notes = useApi<Page<PersonalNote>>(path);
  const transactions = useApi<Page<Transaction>>("/transactions?page=1&page_size=100&sort_by=transaction_date&sort_dir=desc");
  const debts = useApi<Debt[]>("/debts");
  const form = useForm<NoteValues>({ resolver: zodResolver(noteSchema), defaultValues: { title: "", content: "", label: "", transaction_id: "", debt_id: "" } });

  const openCreate = () => {
    setEditing(null);
    form.reset({ title: "", content: "", label: "", transaction_id: "", debt_id: "" });
    setOpen(true);
  };
  const openEdit = (note: PersonalNote) => {
    setEditing(note);
    form.reset({ title: note.title, content: note.content, label: note.label ?? "", transaction_id: note.transaction_id ?? "", debt_id: note.debt_id ?? "" });
    setOpen(true);
  };
  const submit = form.handleSubmit(async (values) => {
    const payload = { ...values, label: values.label || null, transaction_id: values.transaction_id || null, debt_id: values.debt_id || null };
    try {
      if (editing) {
        await api(`/notes/${editing.id}`, { method: "PATCH", body: JSON.stringify(payload) });
        toast.success("Note updated");
      } else {
        await api("/notes", { method: "POST", body: JSON.stringify(payload) });
        toast.success("Note created");
      }
      setOpen(false);
      notes.refresh();
    } catch (error) { toast.error(errorMessage(error)); }
  });
  const confirmDelete = async () => {
    if (!deleteTarget) return;
    await api(`/notes/${deleteTarget.id}`, { method: "DELETE" });
    toast.success("Note deleted");
    setDeleteTarget(null);
    notes.refresh();
  };

  const rows = notes.data?.items ?? [];
  const meta = notes.data?.meta;
  const transactionOptions = (transactions.data?.items ?? []).map((transaction) => ({
    value: transaction.id,
    label: `${formatDate(transaction.transaction_date)} · ${transaction.description} · ${formatMoney(transaction.amount, { decimals: false })}`,
  }));

  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Personal" title="Notes" description="Keep financial observations, reminders and plans alongside optional transaction or debt links." actions={<Button onClick={openCreate}><Plus className="size-4" />New note</Button>} />
      <div className="surface grid gap-3 p-4 sm:grid-cols-[1fr_220px]">
        <Field label="Search notes"><div className="relative"><Search className="absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" /><Input className="pl-8" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} placeholder="Search titles and note text" /></div></Field>
        <Field label="Label"><Input value={label} onChange={(event) => { setLabel(event.target.value); setPage(1); }} placeholder="Filter by label" /></Field>
      </div>
      {notes.error ? <ErrorState message={notes.error} onRetry={notes.refresh} /> : null}
      {notes.loading ? <LoadingBlock rows={5} /> : rows.length ? <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {rows.map((note) => <article key={note.id} className="surface flex flex-col p-4">
          <div className="flex items-start justify-between gap-3"><div className="min-w-0"><h2 className="truncate text-sm font-semibold">{note.title}</h2><p className="mt-1 text-[10px] text-muted-foreground">Updated {formatDate(note.updated_at, "d MMM yyyy, h:mm a")}</p></div><div className="flex gap-1"><Button variant="ghost" size="icon-sm" title="Edit note" onClick={() => openEdit(note)}><Pencil className="size-3.5" /></Button><Button variant="ghost" size="icon-sm" title="Delete note" className="text-destructive hover:text-destructive" onClick={() => setDeleteTarget(note)}><Trash2 className="size-3.5" /></Button></div></div>
          {note.label ? <Pill className="mt-3 w-fit border-primary/20 bg-primary/5 text-primary">{note.label}</Pill> : null}
          <p className="mt-3 whitespace-pre-wrap text-xs leading-5 text-muted-foreground">{note.content}</p>
          {note.transaction_description || note.debt_title ? <p className="mt-auto border-t border-border/70 pt-3 text-[10px] text-muted-foreground">Linked to: {note.transaction_description ?? note.debt_title}</p> : null}
        </article>)}
      </div> : <EmptyState icon={FileText} title="No notes found" description={debouncedSearch || label ? "Try another search or create a note." : "Add a reminder or financial observation for later."} action={<Button size="sm" onClick={openCreate}><Plus className="size-3.5" />Create a note</Button>} />}
      {meta && meta.total_pages > 1 ? <div className="flex items-center justify-between"><p className="text-xs text-muted-foreground">Page {meta.page} of {meta.total_pages} · {meta.total} notes</p><div className="flex gap-2"><Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Previous</Button><Button size="sm" variant="outline" disabled={page >= meta.total_pages} onClick={() => setPage((value) => value + 1)}>Next</Button></div></div> : null}

      <Dialog open={open} onOpenChange={setOpen}><DialogContent className="sm:max-w-xl"><DialogHeader><DialogTitle>{editing ? "Edit note" : "New note"}</DialogTitle><DialogDescription>Notes are separate from financial calculations.</DialogDescription></DialogHeader>
        <form onSubmit={submit} className="space-y-3"><Field label="Title" required error={form.formState.errors.title?.message}><Input {...form.register("title")} placeholder="Monthly observations" /></Field><Field label="Content" required error={form.formState.errors.content?.message}><Textarea rows={8} {...form.register("content")} placeholder="Write a note or reminder…" /></Field><Field label="Label"><Input {...form.register("label")} placeholder="e.g. Reminder" /></Field><Field label="Linked transaction"><NativeSelect value={form.watch("transaction_id") ?? ""} onChange={(value) => form.setValue("transaction_id", value)} options={transactionOptions} placeholder={transactions.loading ? "Loading transactions…" : "No transaction link"} /></Field><Field label="Linked debt"><NativeSelect value={form.watch("debt_id") ?? ""} onChange={(value) => form.setValue("debt_id", value)} options={(debts.data ?? []).map((debt) => ({ value: debt.id, label: `${debt.title} · ${debt.person_name}` }))} placeholder={debts.loading ? "Loading debts…" : "No debt link"} /></Field><DialogFooter><Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" disabled={form.formState.isSubmitting}>{form.formState.isSubmitting ? <Loader2 className="size-4 animate-spin" /> : null}{editing ? "Save note" : "Create note"}</Button></DialogFooter></form>
      </DialogContent></Dialog>
      <ConfirmDialog open={Boolean(deleteTarget)} onOpenChange={(isOpen) => !isOpen && setDeleteTarget(null)} title="Delete this note?" description="This removes the note and its links. Financial records are unaffected." confirmLabel="Delete note" destructive onConfirm={confirmDelete} />
    </div>
  );
}
