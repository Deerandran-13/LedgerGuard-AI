import { useCallback, useEffect, useRef, useState } from "react";
import { Eye, FileUp, Play, UploadCloud } from "lucide-react";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";
import { StatusBadge } from "../components/common/StatusBadge";
import { api } from "../services/api";
import type { DocumentCategory, DocumentRecord } from "../types";
import { formatBytes, formatDateTime } from "../utils/format";

const CATEGORIES: { value: DocumentCategory; label: string }[] = [
  { value: "SUPPLIER_INVOICE", label: "Supplier GST Invoice" },
  { value: "PURCHASE_ORDER", label: "Purchase Order (PO)" },
  { value: "GOODS_RECEIPT_NOTE", label: "Goods Receipt Note (GRN)" },
  { value: "UNKNOWN", label: "Auto-Detect / Unknown" },
];

interface DocumentUploadPageProps {
  onSelectDocument: (documentId: string) => void;
}

export function DocumentUploadPage({ onSelectDocument }: DocumentUploadPageProps) {
  const [category, setCategory] = useState<DocumentCategory>("SUPPLIER_INVOICE");
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [processingId, setProcessingId] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const fetchDocuments = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const data = await api.getDocuments();
      setDocuments(data);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : "Failed to load documents");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchDocuments();
  }, [fetchDocuments]);

  function addFiles(fileList: FileList | null) {
    if (!fileList) return;
    setSelectedFiles(Array.from(fileList));
    setUploadError(null);
    setUploadSuccess(null);
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (selectedFiles.length === 0) {
      setUploadError("Please select or drop at least one PDF, PNG, JPG, or JPEG file.");
      return;
    }

    setUploading(true);
    setUploadError(null);
    setUploadSuccess(null);

    try {
      if (selectedFiles.length === 1) {
        const created = await api.uploadDocument(category, selectedFiles[0]);
        setUploadSuccess(`Uploaded '${created.original_filename}' (${created.category}).`);
      } else {
        const res = await api.uploadDocumentsBatch(category, selectedFiles);
        setUploadSuccess(`Uploaded ${res.uploaded_count} document(s) successfully.`);
      }
      setSelectedFiles([]);
      if (fileInputRef.current) fileInputRef.current.value = "";
      await fetchDocuments();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Document upload failed");
    } finally {
      setUploading(false);
    }
  }

  async function handleProcess(docId: string) {
    setProcessingId(docId);
    setUploadError(null);
    try {
      await api.processDocument(docId);
      await fetchDocuments();
      onSelectDocument(docId);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Document processing failed");
    } finally {
      setProcessingId(null);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Document Upload &amp; Ingestion</h2>
        <p className="mt-1 text-sm text-slate-500">
          Drag and drop Purchase Orders, Goods Receipt Notes, or Supplier GST Invoices (PDF, PNG, JPG, JPEG).
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-slate-200 bg-white p-6 space-y-5"
      >
        <div>
          <label
            htmlFor="doc-category"
            className="block text-xs font-medium uppercase tracking-wider text-slate-600"
          >
            Document Category
          </label>
          <select
            id="doc-category"
            value={category}
            onChange={(e) => setCategory(e.target.value as DocumentCategory)}
            className="mt-1.5 w-full max-w-md rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none"
          >
            {CATEGORIES.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setIsDragging(false);
            addFiles(e.dataTransfer.files);
          }}
          className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
            isDragging
              ? "border-blue-500 bg-blue-50"
              : "border-slate-300 bg-slate-50 hover:border-blue-400"
          }`}
        >
          <UploadCloud className="h-9 w-9 text-blue-600" />
          <p className="mt-3 text-sm font-medium text-slate-800">
            Drag &amp; drop files here, or browse from your computer
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Supports PDF, PNG, JPG, JPEG up to 10 MB per file
          </p>
          <input
            ref={fileInputRef}
            id="doc-file"
            type="file"
            multiple
            accept=".pdf,.png,.jpg,.jpeg"
            onChange={(e) => addFiles(e.target.files)}
            className="hidden"
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="mt-4 rounded-lg border border-slate-300 bg-white px-4 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            Browse Files
          </button>

          {selectedFiles.length > 0 && (
            <div className="mt-4 w-full max-w-lg rounded-lg border border-slate-200 bg-white p-3 text-left text-xs">
              <p className="font-semibold text-slate-700">
                Selected ({selectedFiles.length}):
              </p>
              <ul className="mt-1 space-y-1 text-slate-600">
                {selectedFiles.map((f) => (
                  <li key={f.name} className="flex justify-between">
                    <span className="truncate">{f.name}</span>
                    <span className="shrink-0 text-slate-400">{formatBytes(f.size)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>

        {uploadError && <ErrorBanner message={uploadError} />}
        {uploadSuccess && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
            {uploadSuccess}
          </div>
        )}

        <div className="flex items-center justify-end">
          <button
            type="submit"
            disabled={uploading}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50 transition-colors"
          >
            <UploadCloud className="h-4 w-4" />
            {uploading ? "Uploading..." : "Upload Document(s)"}
          </button>
        </div>
      </form>

      <div className="rounded-xl border border-slate-200 bg-white">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div className="flex items-center gap-2">
            <FileUp className="h-4 w-4 text-blue-600" />
            <h3 className="text-sm font-semibold text-slate-900">Uploaded Documents</h3>
          </div>
          <span className="text-xs text-slate-500">{documents.length} total</span>
        </div>

        {loading ? (
          <LoadingState label="Loading uploaded documents..." />
        ) : loadError ? (
          <div className="p-4">
            <ErrorBanner message={loadError} onRetry={fetchDocuments} />
          </div>
        ) : documents.length === 0 ? (
          <p className="py-10 text-center text-sm text-slate-400">
            No documents uploaded yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3 font-medium">Filename</th>
                  <th className="px-5 py-3 font-medium">Category</th>
                  <th className="px-5 py-3 font-medium">Size</th>
                  <th className="px-5 py-3 font-medium">Status</th>
                  <th className="px-5 py-3 font-medium">Uploaded</th>
                  <th className="px-5 py-3 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {documents.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50">
                    <td className="px-5 py-3 font-medium text-slate-800">{doc.original_filename}</td>
                    <td className="px-5 py-3">
                      <StatusBadge value={doc.category} />
                    </td>
                    <td className="px-5 py-3 text-slate-600">{formatBytes(doc.file_size_bytes)}</td>
                    <td className="px-5 py-3">
                      <StatusBadge value={doc.extraction_status} />
                    </td>
                    <td className="px-5 py-3 text-slate-500">{formatDateTime(doc.created_at)}</td>
                    <td className="px-5 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          disabled={processingId === doc.id}
                          onClick={() => handleProcess(doc.id)}
                          className="inline-flex items-center gap-1 rounded-lg bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 hover:bg-blue-100 disabled:opacity-50"
                        >
                          <Play className="h-3 w-3" />
                          {processingId === doc.id ? "Processing..." : "Extract"}
                        </button>
                        <button
                          type="button"
                          onClick={() => onSelectDocument(doc.id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <Eye className="h-3 w-3" />
                          Inspect
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
