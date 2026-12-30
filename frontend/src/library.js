// Where documents live. The local backend keeps them on disk. The hosted one
// stores nothing, so this browser keeps each document and its search index.

const openStore = () => new Promise((resolve, reject) => {
    const request = indexedDB.open('rag-documents', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('documents', { keyPath: 'id' });
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
});

const run = async (mode, action) => {
    const database = await openStore();
    try {
        return await new Promise((resolve, reject) => {
            const transaction = database.transaction('documents', mode);
            const request = action(transaction.objectStore('documents'));
            transaction.oncomplete = () => resolve(request.result);
            transaction.onerror = transaction.onabort = () => reject(new Error('This browser could not save the document.'));
        });
    } finally {
        database.close();
    }
};

export const readResponse = async (response) => {
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(typeof result.detail === 'string' ? result.detail : 'The request failed. Please try again.');
    }
    return result;
};

const upload = async (file) => {
    const form = new FormData();
    form.append('file', file);
    return readResponse(await fetch('/api/documents', { method: 'POST', body: form }));
};

export const serverLibrary = {
    maxFileMb: 10,
    list: async (signal) => (await readResponse(await fetch('/api/documents', { signal }))).documents,
    add: upload,
    remove: async (id) => readResponse(await fetch(`/api/documents/${encodeURIComponent(id)}`, { method: 'DELETE' })),
    questionData: async () => ({}),
};

export const browserLibrary = ({ max_file_mb: maxFileMb, max_index_mb: maxIndexMb }) => {
    const all = () => run('readonly', store => store.getAll());
    return {
        maxFileMb,
        list: async () => (await all()).map(({ index, ...document }) => document),
        add: async (file) => {
            const { document, index } = await upload(file);
            const others = (await all()).filter(item => item.id !== document.id);
            const size = new Blob([JSON.stringify([index, ...others.map(item => item.index)])]).size;
            if (size > maxIndexMb * 1024 * 1024) {
                throw new Error('Your documents are too large together. Remove one and try again.');
            }
            await run('readwrite', store => store.put({ ...document, index }));
        },
        remove: (id) => run('readwrite', store => store.delete(id)),
        questionData: async () => ({ index: (await all()).flatMap(item => item.index) }),
    };
};
