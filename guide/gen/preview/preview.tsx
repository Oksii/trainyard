import "./preview.css";
import { createRoot } from "react-dom/client";
import { ArticleBody } from "@gibhub/components/article-body/article-body";

// The article as gibhub draws it. Its pictures have to be gibhub uploads there, so here
// they go by such an address, which preview.mjs answers from ../../images.
const body = (await (await fetch("/article.md")).text()).replaceAll(
  "](images/",
  "](/api/articles/images/",
);
createRoot(document.getElementById("root")!).render(
  // gibhub's page itself never scrolls; what is in it does.
  <div className="min-h-0 flex-1 overflow-y-auto">
  <main className="mx-auto max-w-4xl p-4">
    <h1 className="text-mud-50 pb-3 text-xl font-semibold">
      Trainyard: routes, defence and objectives
    </h1>
    <ArticleBody>{body}</ArticleBody>
  </main>
  </div>,
);
