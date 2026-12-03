import * as monaco from "monaco-editor/esm/vs/editor/editor.api";
import EditorWorker from "monaco-editor/esm/vs/editor/editor.worker?worker";
import JsonWorker from "monaco-editor/esm/vs/language/json/json.worker?worker";
import "monaco-editor/esm/vs/basic-languages/python/python.contribution";
import "monaco-editor/esm/vs/basic-languages/markdown/markdown.contribution";
import "monaco-editor/esm/vs/language/json/monaco.contribution";
import "monaco-editor/min/vs/editor/editor.main.css";

type MonacoWindow = Window & {
  MonacoEnvironment?: { getWorker(moduleId: string, label: string): Worker };
};

(window as MonacoWindow).MonacoEnvironment = {
  getWorker(_moduleId: string, label: string) {
    if (label === "json") return new JsonWorker();
    return new EditorWorker();
  },
};

let prepared = false;

export const RENPY_LANGUAGE = "renpy";
export const OWVN_DARK = "owvn-dark";
export const OWVN_LIGHT = "owvn-light";

export function prepareMonaco(): void {
  if (prepared) return;
  prepared = true;

  monaco.languages.register({ id: RENPY_LANGUAGE, extensions: [".rpy"], aliases: ["Ren'Py", "renpy"] });
  monaco.languages.setLanguageConfiguration(RENPY_LANGUAGE, {
    comments: { lineComment: "#" },
    brackets: [
      ["{", "}"],
      ["[", "]"],
      ["(", ")"],
    ],
    autoClosingPairs: [
      { open: "{", close: "}" },
      { open: "[", close: "]" },
      { open: "(", close: ")" },
      { open: "\"", close: "\"" },
      { open: "'", close: "'" },
    ],
    surroundingPairs: [
      { open: "{", close: "}" },
      { open: "[", close: "]" },
      { open: "(", close: ")" },
      { open: "\"", close: "\"" },
    ],
    indentationRules: {
      increaseIndentPattern: /:\s*(#.*)?$/ ,
      decreaseIndentPattern: /^\s*(return|pass|jump|call|elif|else)\b/,
    },
    folding: {
      markers: {
        start: /^\s*#region\b/,
        end: /^\s*#endregion\b/,
      },
    },
    onEnterRules: [
      {
        beforeText: /^\s*(label|menu|if|elif|else|while|python|init|screen|transform|style|image|define)\b.*:\s*$/,
        action: { indentAction: monaco.languages.IndentAction.Indent },
      },
    ],
  });
  monaco.languages.setMonarchTokensProvider(RENPY_LANGUAGE, {
    defaultToken: "",
    tokenPostfix: ".renpy",
    keywords: [
      "label", "jump", "call", "return", "menu", "if", "elif", "else", "while",
      "python", "init", "screen", "transform", "style", "image", "define", "default",
      "show", "hide", "scene", "with", "play", "stop", "queue", "pause", "voice",
      "window", "nvl", "layeredimage", "translate", "at", "as", "behind", "onlayer",
      "camera", "input", "key", "timer", "use", "modal", "zorder", "tag", "block",
    ],
    builtins: [
      "Character", "DynamicCharacter", "Text", "Image", "Solid", "Frame", "Transform",
      "AudioPositionValue", "Position", "Color", "Fixed", "Composite", "ConditionSwitch",
      "True", "False", "None", "renpy", "store", "config", "persistent", "gui", "narrator",
    ],
    operators: ["=", "+", "-", "*", "/", "%", "<", ">", "==", "!=", "<=", ">=", "and", "or", "not", "in"],
    symbols: /[=><!~?:&|+\-*\/\^%]+/,
    tokenizer: {
      root: [
        [/^\s*#.*$/, "comment"],
        [/#.*$/, "comment"],
        [/^(\s*)(label)(\s+)([A-Za-z_][\w.]*)/, ["white", "keyword", "white", "type.identifier"]],
        [/^(\s*)(jump|call)(\s+)([A-Za-z_][\w.]*)/, ["white", "keyword", "white", "variable"]],
        [/^(\s*)(define|default)(\s+)([A-Za-z_][\w.]*)/, ["white", "keyword", "white", "variable.name"]],
        [/^\s*(image|screen|transform|style|init|python|menu|layeredimage)\b/, "keyword"],
        [/\b(if|elif|else|while|return|pass|in|and|or|not)\b/, "keyword.control"],
        [/\b(show|hide|scene|with|at|as|behind|onlayer|play|stop|queue|pause|voice|window|nvl)\b/, "keyword.operator"],
        [/\b(True|False|None)\b/, "constant.language"],
        [/\b\d+(\.\d+)?\b/, "number"],
        [/[a-zA-Z_]\w*(?=\s*=)/, "variable.name"],
        [/\$.*$/, "source.python"],
        [/\[.*?\]/, "variable.parameter"],
        [/\{.*?\}/, "string.interpolated"],
        [/"/, { token: "string.quote", bracket: "@open", next: "@double" }],
        [/'/, { token: "string.quote", bracket: "@open", next: "@single" }],
        [/[{}()\[\]]/, "@brackets"],
        [/[<>](?!@symbols)/, "@brackets"],
        [/@symbols/, { cases: { "@operators": "operator", "@default": "" } }],
        [/[A-Za-z_]\w*/, { cases: { "@keywords": "keyword", "@builtins": "predefined", "@default": "identifier" } }],
      ],
      double: [
        [/[^\\"]+/, "string"],
        [/\\./, "string.escape"],
        [/"/, { token: "string.quote", bracket: "@close", next: "@pop" }],
      ],
      single: [
        [/[^\\']+/, "string"],
        [/\\./, "string.escape"],
        [/'/, { token: "string.quote", bracket: "@close", next: "@pop" }],
      ],
    },
  } as monaco.languages.IMonarchLanguage);

  monaco.editor.defineTheme(OWVN_DARK, {
    base: "vs-dark",
    inherit: true,
    rules: [
      { token: "keyword", foreground: "d9b36c" },
      { token: "keyword.control", foreground: "d9b36c" },
      { token: "keyword.operator", foreground: "8fb7c9" },
      { token: "type.identifier", foreground: "79c39b", fontStyle: "bold" },
      { token: "variable.name", foreground: "a6c7e8" },
      { token: "variable", foreground: "a6c7e8" },
      { token: "variable.parameter", foreground: "dba36e" },
      { token: "predefined", foreground: "86b8d9" },
      { token: "string", foreground: "b9cf9b" },
      { token: "string.escape", foreground: "dba36e" },
      { token: "comment", foreground: "5f7488", fontStyle: "italic" },
      { token: "number", foreground: "dba36e" },
      { token: "source.python", foreground: "c6b6e4" },
    ],
    colors: {
      "editor.background": "#0b121a",
      "editor.foreground": "#c6d2df",
      "editorLineNumber.foreground": "#415365",
      "editorLineNumber.activeForeground": "#cda86d",
      "editor.selectionBackground": "#24445d",
      "editor.inactiveSelectionBackground": "#1a3042",
      "editorCursor.foreground": "#d9b36c",
      "editorIndentGuide.background1": "#16222f",
      "editorWidget.background": "#111a25",
      "editorSuggestWidget.background": "#111a25",
      "editorSuggestWidget.selectedBackground": "#1b2a3a",
      "editorHoverWidget.background": "#111a25",
      "editorMarkerNavigation.background": "#111a25",
    },
  });
  monaco.editor.defineTheme(OWVN_LIGHT, {
    base: "vs",
    inherit: true,
    rules: [
      { token: "keyword", foreground: "8a6215" },
      { token: "type.identifier", foreground: "276b45", fontStyle: "bold" },
      { token: "string", foreground: "386b2d" },
      { token: "comment", foreground: "7b8b96", fontStyle: "italic" },
      { token: "number", foreground: "9b4b1f" },
    ],
    colors: {
      "editor.background": "#fbfaf6",
      "editor.foreground": "#24313d",
      "editorLineNumber.foreground": "#9aa7b2",
      "editorLineNumber.activeForeground": "#8a6215",
      "editor.selectionBackground": "#dce8ef",
    },
  });
}

export function languageForPath(path: string, owner: string): string {
  const lower = path.toLowerCase();
  if (lower.endsWith(".rpy")) return RENPY_LANGUAGE;
  if (lower.endsWith(".py")) return "python";
  if (lower.endsWith(".json")) return "json";
  if (lower.endsWith(".md")) return "markdown";
  if (lower.endsWith(".txt")) return "plaintext";
  return owner === "generated" ? "plaintext" : "plaintext";
}

export function modelUri(path: string): monaco.Uri {
  return monaco.Uri.parse("inmemory://owvn/" + path.split("/").map(encodeURIComponent).join("/"));
}

export function pathFromModel(model: monaco.editor.ITextModel): string {
  return decodeURIComponent(model.uri.path.replace(/^\//, "")).split("/").map(decodeURIComponent).join("/");
}

export { monaco };