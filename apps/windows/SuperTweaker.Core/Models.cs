using System.Text.Json.Serialization;

namespace SuperTweaker.Core;

public sealed class LocalizedText
{
    [JsonPropertyName("ru")] public string Ru { get; set; } = "";
    [JsonPropertyName("en")] public string En { get; set; } = "";
    [JsonPropertyName("be")] public string Be { get; set; } = "";
    [JsonPropertyName("uk")] public string Uk { get; set; } = "";
    [JsonPropertyName("ka")] public string Ka { get; set; } = "";
    [JsonPropertyName("kk")] public string Kk { get; set; } = "";
    [JsonPropertyName("lt")] public string Lt { get; set; } = "";
    [JsonPropertyName("et")] public string Et { get; set; } = "";
    [JsonPropertyName("pl")] public string Pl { get; set; } = "";
    [JsonPropertyName("mn")] public string Mn { get; set; } = "";
    [JsonPropertyName("zh-Hans")] public string ZhHans { get; set; } = "";

    public string For(string lang)
    {
        var chosen = lang switch
        {
            "ru" => Ru,
            "en" => En,
            "be" => Be,
            "uk" => Uk,
            "ka" => Ka,
            "kk" => Kk,
            "lt" => Lt,
            "et" => Et,
            "pl" => Pl,
            "mn" => Mn,
            "zh-Hans" => ZhHans,
            _ => "",
        };
        if (!string.IsNullOrWhiteSpace(chosen)) return chosen;
        if (!string.IsNullOrWhiteSpace(En)) return En;
        return Ru;
    }
}

public sealed class Tweak
{
    [JsonPropertyName("id")] public string Id { get; set; } = "";
    [JsonPropertyName("category")] public string Category { get; set; } = "";
    [JsonPropertyName("ui_category")] public string UiCategory { get; set; } = "system";
    [JsonPropertyName("title")] public LocalizedText Title { get; set; } = new();
    [JsonPropertyName("description")] public LocalizedText Description { get; set; } = new();
    [JsonPropertyName("risk")] public string Risk { get; set; } = "safe";
    [JsonPropertyName("reversible")] public bool Reversible { get; set; }
    [JsonPropertyName("requires_restart")] public string RequiresRestart { get; set; } = "none";
    [JsonPropertyName("requires_admin")] public bool RequiresAdmin { get; set; }
    [JsonPropertyName("check")] public string Check { get; set; } = "";
    [JsonPropertyName("apply")] public string Apply { get; set; } = "";
    [JsonPropertyName("undo")] public string Undo { get; set; } = "";
    [JsonPropertyName("check_applied")] public string? CheckApplied { get; set; }
    [JsonPropertyName("control_type")] public string ControlType { get; set; } = "toggle";
    [JsonPropertyName("tags")] public List<string> Tags { get; set; } = new();
    [JsonPropertyName("applies_to")] public List<string> AppliesTo { get; set; } = new();
    [JsonPropertyName("manual_only")] public bool ManualOnly { get; set; }
    [JsonPropertyName("conflicts_with")] public List<string> ConflictsWith { get; set; } = new();
}

public sealed class Preset
{
    [JsonPropertyName("id")] public string Id { get; set; } = "";
    [JsonPropertyName("title")] public LocalizedText Title { get; set; } = new();
    [JsonPropertyName("summary")] public LocalizedText Summary { get; set; } = new();
    [JsonPropertyName("tweaks")] public Dictionary<string, List<string>> Tweaks { get; set; } = new();
}

public sealed class CommandResult
{
    [JsonPropertyName("tweakId")] public string TweakId { get; set; } = "";
    [JsonPropertyName("op")] public string Op { get; set; } = "";
    [JsonPropertyName("exitCode")] public int ExitCode { get; set; }
    [JsonPropertyName("stdout")] public string Stdout { get; set; } = "";
    [JsonPropertyName("stderr")] public string Stderr { get; set; } = "";
    [JsonPropertyName("exceptionType")] public string? ExceptionType { get; set; }
    public string Timestamp { get; set; } = DateTimeOffset.Now.ToString("o");
    [JsonPropertyName("status")] public string? Status { get; set; }
    [JsonPropertyName("dryRun")] public bool DryRun { get; set; }
}
