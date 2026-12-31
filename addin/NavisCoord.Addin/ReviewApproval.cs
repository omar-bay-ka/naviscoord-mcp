using System;
using System.Collections.Generic;
using System.Linq;
using System.Security.Principal;
using System.Windows.Forms;

namespace NavisCoord
{
    // Queue and dialog run on the UI thread. Only the ribbon can submit a decision.
    internal static class ReviewApproval
    {
        private sealed class Proposal
        {
            internal string Id, Project, Kind, Purpose, Summary, Fingerprint;
            internal DateTime Expires;
            internal Dictionary<string, object> Decision;
        }

        private static readonly Dictionary<string, Proposal> Proposals = new Dictionary<string, Proposal>();
        private static string Operator
        {
            get { using (var identity = WindowsIdentity.GetCurrent()) return identity.Name; }
        }

        private static string[] Configured => (Environment.GetEnvironmentVariable("NAVISCOORD_REVIEW_OPERATORS") ?? "")
            .Split(new[] { ';' }, StringSplitOptions.RemoveEmptyEntries);
        internal static bool OperatorConfigured => Configured.Length > 0;

        private static bool CanDecide(string project, string account) => Configured.Any(entry =>
            string.Equals(entry.Trim(), project + "=" + account, StringComparison.OrdinalIgnoreCase));

        private static void Prune()
        {
            foreach (var key in Proposals.Where(pair => pair.Value.Expires <= DateTime.UtcNow).Select(pair => pair.Key).ToArray())
                Proposals.Remove(key);
        }

        internal static Dictionary<string, object> Access(Dictionary<string, object> payload, bool stage)
        {
            try
            {
                var args = new SectionArguments(payload);
                var doc = Router.RequireDocument();
                var fingerprint = DocumentContext.Fingerprint(doc);
                var id = args.Text("proposal_id");
                if (id.Length != 64 || id.Any(c => !Uri.IsHexDigit(c)) || args.Text("expected_document_fingerprint") != fingerprint)
                    throw new SectionException("approval_scope_changed", "The proposal does not belong to the current review document.");
                Prune();
                if (stage)
                {
                    args.Keys("proposal_id", "expected_document_fingerprint", "target_id", "project_id", "record_kind", "purpose", "summary");
                    var project = args.Text("project_id");
                    var kind = args.Choice("record_kind", "", "requirement", "mapping", "waiver", "issue", "template", "project_change");
                    var purpose = args.Choice("purpose", "", "approve", "revoke", "verify_resolution");
                    var summary = (string)args.Raw("summary");
                    if (string.IsNullOrWhiteSpace(summary) || summary.Length > 131072)
                        throw SectionArguments.Invalid("summary", "the exact proposal record, up to 128 KiB");
                    if (!CanDecide(project, Operator))
                        throw new SectionException("review_operator_unconfigured", "Configure the local Windows account for this project.");
                    if (Proposals.TryGetValue(id, out var existing))
                    {
                        if (existing.Fingerprint != fingerprint || existing.Project != project || existing.Kind != kind ||
                            existing.Purpose != purpose || existing.Summary != summary)
                            throw new SectionException("approval_proposal_conflict", "This proposal ID refers to different review evidence.");
                    }
                    else
                    {
                        if (Proposals.Count >= 128)
                            throw new SectionException("approval_queue_full", "Review pending proposals before staging more.");
                        Proposals[id] = new Proposal { Id = id, Project = project, Kind = kind, Purpose = purpose,
                            Summary = summary, Fingerprint = fingerprint, Expires = DateTime.UtcNow.AddHours(24) };
                    }
                }
                else args.Keys("proposal_id", "expected_document_fingerprint", "target_id", "expected_summary");
                if (!Proposals.TryGetValue(id, out var proposal) || proposal.Fingerprint != fingerprint)
                    throw new SectionException("approval_proposal_unavailable", "The proposal is unavailable in this session.");
                if (!stage && args.Has("expected_summary") &&
                    (!(args.Raw("expected_summary") is string requestedSummary) || proposal.Summary != requestedSummary ||
                    proposal.Kind != "project_change" || !CanDecide(proposal.Project, Operator)))
                    throw new SectionException("approval_proposal_conflict", "The recorded decision does not describe this exact project change.");
                return new Dictionary<string, object> { ["proposal_id"] = id,
                    ["status"] = proposal.Decision == null ? "awaiting_operator" : "decided", ["decision"] = proposal.Decision };
            }
            catch (SectionException error) { return SpatialService.Failure(error); }
        }

        internal static Dictionary<string, object> ProjectDecision(string id, string project, string fingerprint, string summary)
        {
            Prune();
            if (!Proposals.TryGetValue(id, out var proposal) || proposal.Kind != "project_change" ||
                proposal.Project != project || proposal.Fingerprint != fingerprint || proposal.Summary != summary ||
                proposal.Purpose != "approve" || proposal.Decision == null ||
                Json.Str(proposal.Decision, "decision") != "approve" ||
                !CanDecide(project, Json.Str(proposal.Decision, "operator")))
                throw new SectionException("approval_required", "Approve the exact project preview in the NavisCoord Review dialog.");
            return proposal.Decision;
        }

        internal static void Show()
        {
            Prune();
            var fingerprint = DocumentContext.Fingerprint(Autodesk.Navisworks.Api.Application.ActiveDocument);
            var account = Operator;
            var pending = Proposals.Values.Where(item => item.Decision == null && item.Fingerprint == fingerprint &&
                CanDecide(item.Project, account)).OrderBy(item => item.Expires).ToArray();
            if (pending.Length == 0)
            {
                MessageBox.Show("No decisions are pending for this document and Windows account.", "NavisCoord Review");
                return;
            }
            using (var window = new Form { Text = "NavisCoord Review", Width = 850, Height = 560, StartPosition = FormStartPosition.CenterScreen })
            using (var list = new ListBox { Dock = DockStyle.Left, Width = 235 })
            using (var text = new TextBox { Dock = DockStyle.Fill, ReadOnly = true, Multiline = true, ScrollBars = ScrollBars.Both })
            using (var buttons = new FlowLayoutPanel { Dock = DockStyle.Bottom, Height = 48 })
            using (var approve = new Button { Text = "Confirm", AutoSize = true })
            using (var reject = new Button { Text = "Reject", AutoSize = true })
            using (var close = new Button { Text = "Close", AutoSize = true, DialogResult = DialogResult.Cancel })
            {
                foreach (var item in pending) list.Items.Add(item.Kind + " · " + item.Project + " · " + item.Id.Substring(0, 8));
                list.SelectedIndexChanged += (sender, args) =>
                {
                    if (list.SelectedIndex < 0) return;
                    var item = pending[list.SelectedIndex];
                    text.Text = "Action: " + item.Purpose + Environment.NewLine + "Operator: " + account + Environment.NewLine +
                        "Project: " + item.Project + Environment.NewLine + Environment.NewLine + item.Summary;
                };
                approve.Click += (sender, args) => Decide("approve");
                reject.Click += (sender, args) => Decide("reject");
                void Decide(string answer)
                {
                    if (list.SelectedIndex < 0) return;
                    var item = pending[list.SelectedIndex];
                    if (item.Decision != null || item.Expires <= DateTime.UtcNow || !CanDecide(item.Project, account) ||
                        item.Fingerprint != DocumentContext.Fingerprint(Autodesk.Navisworks.Api.Application.ActiveDocument)) return;
                    if (MessageBox.Show(window, "Record " + answer + " for " + item.Kind + " (" + item.Purpose + ")?",
                        "NavisCoord Review", MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
                    item.Decision = new Dictionary<string, object> { ["proposal_id"] = item.Id, ["decision"] = answer,
                        ["operator"] = account, ["decided_at"] = DateTime.UtcNow.ToString("o"), ["purpose"] = item.Purpose,
                        ["channel"] = "navisworks_review_dialog" };
                    window.Close();
                }
                buttons.Controls.Add(approve);
                buttons.Controls.Add(reject);
                buttons.Controls.Add(close);
                window.Controls.Add(text);
                window.Controls.Add(list);
                window.Controls.Add(buttons);
                window.CancelButton = close;
                list.SelectedIndex = 0;
                window.ShowDialog();
            }
        }
    }
}
