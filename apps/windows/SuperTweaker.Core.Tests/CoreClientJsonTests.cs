using SuperTweaker.Core;
using Xunit;

namespace SuperTweaker.Core.Tests;

public class CoreClientJsonTests
{
    [Fact]
    public void ParsesRealCoreStatusJson()
    {
        Environment.SetEnvironmentVariable("SUPERTWEAKER_BACKEND", "fake");
        var catalog = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", "..", "..", "catalog"));
        if (Directory.Exists(catalog)) Environment.SetEnvironmentVariable("SUPERTWEAKER_CATALOG", catalog);
        var result = CoreClient.Run("status", "win_explorer_show_file_ext", dryRun: false);
        Assert.False(string.IsNullOrWhiteSpace(result.TweakId), result.Stderr);
        Assert.Equal("win_explorer_show_file_ext", result.TweakId);
        Assert.Equal("status", result.Op);
    }

    [Fact]
    public void StatusManyParsesCamelCaseKeys()
    {
        Environment.SetEnvironmentVariable("SUPERTWEAKER_BACKEND", "fake");
        var catalog = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", "..", "..", "catalog"));
        if (Directory.Exists(catalog)) Environment.SetEnvironmentVariable("SUPERTWEAKER_CATALOG", catalog);
        var map = CoreClient.StatusMany(new[] { "win_explorer_show_file_ext", "win_taskbar_align_left" });
        Assert.True(map.ContainsKey("win_explorer_show_file_ext"), "core JSON was not parsed");
        Assert.Contains(map["win_explorer_show_file_ext"], new[] { "applied", "idle", "unknown" });
    }
}
