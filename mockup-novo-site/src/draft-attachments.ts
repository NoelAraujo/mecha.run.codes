interface DraftAttachment {
  id: number;
  file: File;
}

async function draftFiles(
  key: string,
  update?: (files: DraftAttachment[]) => DraftAttachment[],
): Promise<DraftAttachment[]> {
  const db = await new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open('runcodes-exercise-drafts', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('attachments');
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  try {
    return await new Promise((resolve, reject) => {
      const transaction = db.transaction('attachments', update ? 'readwrite' : 'readonly');
      const store = transaction.objectStore('attachments');
      const request = store.get(key);
      let files: DraftAttachment[] = [];
      let error: unknown;
      request.onsuccess = () => {
        try {
          files = (request.result as DraftAttachment[] | undefined) ?? [];
          if (update) {
            files = update(files);
            if (files.length) store.put(files, key);
            else store.delete(key);
          }
        } catch (cause) {
          error = cause;
          transaction.abort();
        }
      };
      transaction.oncomplete = () => resolve(files);
      transaction.onabort = () => reject(error ?? transaction.error);
    });
  } finally {
    db.close();
  }
}

export function draftAttachments(key: string) {
  return {
    list: () => draftFiles(key),
    async add(file: File): Promise<DraftAttachment> {
      let added: DraftAttachment | undefined;
      await draftFiles(key, (files) => {
        if (files.some((item) => item.file.name === file.name)) {
          throw new Error('Já existe um arquivo com esse nome no rascunho.');
        }
        added = { id: Math.max(0, ...files.map((item) => item.id)) + 1, file };
        return [...files, added];
      });
      return added!;
    },
    async remove(id: number): Promise<void> {
      await draftFiles(key, (files) => files.filter((item) => item.id !== id));
    },
    async clear(): Promise<void> {
      await draftFiles(key, () => []);
    },
  };
}
