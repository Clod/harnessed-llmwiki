# 8. Relations

A user reads the page Calcium and wants to know which other pages talk about
calcium, and which documents back them. The «See also» list of the page names
a few pages, but not the documents, and not the pages that link to Calcium. The
tab **Relations** draws the wiki as a graph, in which each page and each document
is a node. Each line joins a page to a page it links to, or to a document it
cites.

![The tab Relations of the wiki nutrition: a graph of 34 nodes and 100
relations, with groups around Potassium, Calcium, Iron and Vitamin C, and at
the left the field «Search for a page…», the boxes «Show summaries» and «Show
sources», and the legend Concept, Summary and Source.](images/08_1-relations.png)

## Read the graph

- **Dark blue nodes** are concept pages, **light blue nodes** summary pages,
  and **yellow nodes** documents of `sources/`. A larger node has more lines.
- **The line at the bottom of the panel** counts the nodes and the relations
  shown now.
- The pages `index`, `overview` and `log` are not nodes.

## Use the graph

1. Open the tab **Relations**.
2. Type the title of a page in the field «Search for a page…» and press Enter.
   The graph centres on the page and highlights it.
3. Tick **Show sources** to add the documents. Untick **Show summaries** to hide
   the summary pages.
4. Use the buttons of the top right corner to zoom in, to zoom out, and **Fit**
   to see the whole graph.
5. Click a page node to open the page. Click a document node to open the
   document in a new tab.

## The graph of one page

**Relations** in the toolbar of a page, in the tab **Read**, shows only that
page and the pages related to it. **Depth 1** keeps the pages linked to it
directly. **Depth 2** adds the pages those pages link to. This graph shows the
documents from the start: untick **Show sources** to hide them. **See the whole
graph** returns to the graph of the wiki, and **Read the page** returns to the
page.

## Example

In the wiki `nutrition`, the graph of the screenshot has 34 nodes and 100
relations. The node Calcium sits among Osteoporosis, Vitamin D, Calcium
Citrate and the summary node Ods Calcium, the summary page of the document
`ods-calcium.md`. The potassium pages form a group of their own, at the top
left: no line joins them to the calcium pages.

## What the graph does not do

- **Edit links.** The graph only reads. Links change when a page is edited,
  ingested or repaired.
- **Weigh a relation.** A line says that a page links to a page or cites a
  document. The line does not say how much of the page depends on it.
