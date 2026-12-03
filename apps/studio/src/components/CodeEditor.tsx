import { useEffect, useRef, type CSSProperties } from "react";
import { invoke } from "../api";
import { monaco, prepareMonaco, modelUri, pathFromModel, languageForPath } from "../monaco";
import type { CodeDiagnostic, CodeFile, CodeLocation, CodeNavigationResult } from "../types";
import { shortcutMatches } from "../shortcuts";

export interface EditorDocument {
  path: string;
  text: string;
  owner: "generated" | "authored" | "custom";
  editable: boolean;
}

export interface RevealTarget { path: string; line: number; column: number; nonce: number }

interface Props {
  documents: EditorDocument[];
  activePath: string | null;
  diagnostics: CodeDiagnostic[];
  reveal: RevealTarget | null;
  fontSize: number;
  tabSize: number;
  wordWrap: "off" | "on";
  minimap: boolean;
  theme: string;
  saveShortcut: string;
  quickOpenShortcut: string;
  searchShortcut: string;
  onTextChange(path: string, text: string): void;
  onSave(path: string): void;
  onQuickOpen(): void;
  onSearch(): void;
  onCursor(path: string, line: number, column: number, selected: number): void;
  onOpenLocation(location: CodeLocation): void;
}

export default function CodeEditor({
  documents,
  activePath,
  diagnostics,
  reveal,
  fontSize,
  tabSize,
  wordWrap,
  minimap,
  theme,
  saveShortcut,
  quickOpenShortcut,
  searchShortcut,
  onTextChange,
  onSave,
  onQuickOpen,
  onSearch,
  onCursor,
  onOpenLocation,
}: Props) {
  const hostRef = useRef<HTMLDivElement>(null);
  const editorRef = useRef<monaco.editor.IStandaloneCodeEditor | null>(null);
  const modelsRef = useRef(new Map<string, monaco.editor.ITextModel>());
  const viewStatesRef = useRef(new Map<string, monaco.editor.ICodeEditorViewState | null>());
  const activeRef = useRef<string | null>(activePath);
  const docsRef = useRef(documents);
  docsRef.current = documents;
  const documentKey = documents.map((doc) => doc.path).join("\u0000");
  const shortcutsRef = useRef({ saveShortcut, quickOpenShortcut, searchShortcut });
  shortcutsRef.current = { saveShortcut, quickOpenShortcut, searchShortcut };
  const callbacksRef = useRef({ onTextChange, onSave, onQuickOpen, onSearch, onCursor, onOpenLocation });
  callbacksRef.current = { onTextChange, onSave, onQuickOpen, onSearch, onCursor, onOpenLocation };

  const ensureModel = (path: string, text: string, language: string) => {
    const existing = modelsRef.current.get(path);
    if (existing) return existing;
    const model = monaco.editor.createModel(text, language, modelUri(path));
    modelsRef.current.set(path, model);
    return model;
  };

  useEffect(() => {
    prepareMonaco();
    if (!hostRef.current) return undefined;
    const editor = monaco.editor.create(hostRef.current, {
      model: null,
      theme,
      fontSize,
      tabSize,
      wordWrap,
      minimap: { enabled: minimap },
      automaticLayout: true,
      fontFamily: "Cascadia Code, Consolas, ui-monospace, monospace",
      fontLigatures: false,
      lineNumbersMinChars: 4,
      lineHeight: 19,
      renderWhitespace: "selection",
      scrollBeyondLastLine: false,
      smoothScrolling: true,
      cursorBlinking: "smooth",
      cursorSmoothCaretAnimation: "on",
      bracketPairColorization: { enabled: true },
      guides: { bracketPairs: true, indentation: true },
      folding: true,
      foldingStrategy: "indentation",
      showFoldingControls: "mouseover",
      padding: { top: 12, bottom: 20 },
      suggest: { showWords: true },
      fixedOverflowWidgets: true,
      stickyScroll: { enabled: false },
      quickSuggestions: { other: true, comments: false, strings: false },
    });
    editorRef.current = editor;
    const change = editor.onDidChangeModelContent(() => {
      const model = editor.getModel();
      if (!model) return;
      const path = pathFromModel(model);
      callbacksRef.current.onTextChange(path, model.getValue());
    });
    const cursor = editor.onDidChangeCursorSelection(() => {
      const model = editor.getModel();
      if (!model) return;
      const position = editor.getPosition();
      if (!position) return;
      const selection = editor.getSelection();
      const selected = selection ? model.getValueInRange(selection).length : 0;
      callbacksRef.current.onCursor(pathFromModel(model), position.lineNumber, position.column, selected);
    });
    const keydown = (event: KeyboardEvent) => {
      const shortcuts = shortcutsRef.current;
      if (shortcutMatches(event, shortcuts.saveShortcut)) {
        event.preventDefault();
        event.stopPropagation();
        const model = editor.getModel();
        if (model) callbacksRef.current.onSave(pathFromModel(model));
      } else if (shortcutMatches(event, shortcuts.quickOpenShortcut)) {
        event.preventDefault();
        event.stopPropagation();
        callbacksRef.current.onQuickOpen();
      } else if (shortcutMatches(event, shortcuts.searchShortcut)) {
        event.preventDefault();
        event.stopPropagation();
        callbacksRef.current.onSearch();
      }
    };
    hostRef.current.addEventListener("keydown", keydown, true);

    const resolveLocations = async (locations: CodeLocation[]) => {
      const resolved: monaco.languages.Location[] = [];
      for (const item of locations) {
        if (!modelsRef.current.has(item.path)) {
          try {
            const file = await invoke<CodeFile>("code.read", { path: item.path });
            ensureModel(item.path, file.text, languageForPath(file.path, file.owner));
          } catch {
            continue;
          }
        }
        resolved.push({
          uri: modelUri(item.path),
          range: new monaco.Range(item.line, item.column, item.line, Math.max(item.column + 1, item.endColumn)),
        });
        callbacksRef.current.onOpenLocation(item);
      }
      return resolved;
    };

    const definitionProvider = monaco.languages.registerDefinitionProvider(["renpy", "python", "json", "markdown", "plaintext"], {
      async provideDefinition(model, position) {
        const path = pathFromModel(model);
        try {
          const result = await invoke<CodeNavigationResult>("code.definitions", {
            path, line: position.lineNumber, column: position.column,
          });
          return await resolveLocations(result.locations);
        } catch {
          return [];
        }
      },
    });
    const referenceProvider = monaco.languages.registerReferenceProvider(["renpy", "python", "json", "markdown", "plaintext"], {
      async provideReferences(model, position) {
        const path = pathFromModel(model);
        try {
          const result = await invoke<CodeNavigationResult>("code.references", {
            path, line: position.lineNumber, column: position.column,
          });
          return await resolveLocations(result.locations);
        } catch {
          return [];
        }
      },
    });

    return () => {
      hostRef.current?.removeEventListener("keydown", keydown, true);
      definitionProvider.dispose();
      referenceProvider.dispose();
      change.dispose();
      cursor.dispose();
      for (const model of modelsRef.current.values()) model.dispose();
      modelsRef.current.clear();
      editor.dispose();
      editorRef.current = null;
    };
    // The editor is created once; option changes are applied below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const editor = editorRef.current;
    if (!editor) return;
    const wanted = new Set(documents.map((doc) => doc.path));
    for (const [path, model] of [...modelsRef.current]) {
      if (!wanted.has(path)) {
        if (editor.getModel() === model) editor.setModel(null);
        model.dispose();
        modelsRef.current.delete(path);
        viewStatesRef.current.delete(path);
      }
    }
    for (const doc of documents) {
      const existing = modelsRef.current.get(doc.path);
      if (existing) {
        if (existing.getValue() !== doc.text) existing.setValue(doc.text);
      } else {
        ensureModel(doc.path, doc.text, languageForPath(doc.path, doc.owner));
      }
    }
  }, [documents]);

  useEffect(() => {
    const editor = editorRef.current;
    if (!editor || !activePath) return;
    const prev = activeRef.current;
    if (prev && prev !== activePath && editor.getModel()) {
      viewStatesRef.current.set(prev, editor.saveViewState());
    }
    const model = modelsRef.current.get(activePath);
    if (!model) return;
    if (editor.getModel() !== model) {
      editor.setModel(model);
      const state = viewStatesRef.current.get(activePath);
      if (state) editor.restoreViewState(state);
    }
    activeRef.current = activePath;
  }, [activePath, documentKey]);

  useEffect(() => {
    const editor = editorRef.current;
    if (!editor) return;
    editor.updateOptions({ fontSize, tabSize, wordWrap, minimap: { enabled: minimap }, theme });
    monaco.editor.setTheme(theme);
  }, [fontSize, tabSize, wordWrap, minimap, theme]);

  useEffect(() => {
    const editor = editorRef.current;
    if (!editor || !reveal) return;
    const model = modelsRef.current.get(reveal.path);
    if (!model) return;
    if (editor.getModel() !== model) editor.setModel(model);
    const position = { lineNumber: Math.max(1, reveal.line), column: Math.max(1, reveal.column) };
    editor.setSelection(new monaco.Selection(position.lineNumber, position.column, position.lineNumber, position.column));
    editor.revealPositionInCenter(position, monaco.editor.ScrollType.Smooth);
    editor.focus();
  }, [reveal]);

  useEffect(() => {
    for (const [path, model] of modelsRef.current) {
      const markers = diagnostics
        .filter((item) => item.path === path)
        .map((item) => ({
          severity: item.severity === "error" ? monaco.MarkerSeverity.Error : item.severity === "warning" ? monaco.MarkerSeverity.Warning : monaco.MarkerSeverity.Info,
          message: item.code + ": " + item.message,
          startLineNumber: Math.max(1, item.line),
          startColumn: Math.max(1, item.column),
          endLineNumber: Math.max(1, item.line),
          endColumn: Math.max(item.column + 1, item.endColumn || item.column + 1),
          source: item.source || "owvn",
          code: item.code,
        }));
      monaco.editor.setModelMarkers(model, "owvn", markers);
    }
  }, [diagnostics, documentKey]);

  return <div className="monaco-host" ref={hostRef} style={{ "--editor-font-size": fontSize + "px" } as CSSProperties} />;
}
