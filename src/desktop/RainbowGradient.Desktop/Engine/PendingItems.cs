using System.Text.RegularExpressions;

namespace RainbowGradient.Desktop.Engine;

public sealed record PendingItem(string Id, string Title, string Priority);

public static partial class PendingItems
{
    /// <summary>Itens da seção "## Abertas" do PENDENCIAS.md no formato do AI Engine Tools.</summary>
    public static IReadOnlyList<PendingItem> ParseOpen(string markdown)
    {
        var items = new List<PendingItem>();
        var inOpen = false;
        PendingItem? current = null;
        foreach (var raw in markdown.Split('\n'))
        {
            var line = raw.TrimEnd('\r');
            if (line.StartsWith("## ", StringComparison.Ordinal))
            {
                inOpen = line.Trim() == "## Abertas";
                continue;
            }
            if (!inOpen)
            {
                continue;
            }
            var head = Heading().Match(line);
            if (head.Success)
            {
                if (current is not null)
                {
                    items.Add(current);
                }
                current = new PendingItem(head.Groups[1].Value, head.Groups[2].Value.Trim(), "");
                continue;
            }
            var prio = Priority().Match(line);
            if (prio.Success && current is not null)
            {
                current = current with { Priority = prio.Groups[1].Value };
            }
        }
        if (current is not null)
        {
            items.Add(current);
        }
        return items;
    }

    [GeneratedRegex(@"^###\s+(PEND-\d+)\s+[—-]\s+(.+)$")]
    private static partial Regex Heading();

    [GeneratedRegex(@"^-\s+Prioridade:\s+(P\d)")]
    private static partial Regex Priority();
}
