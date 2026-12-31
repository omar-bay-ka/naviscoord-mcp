using System;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class ModelRevision
    {
        private Document _document;
        private string _epoch = Guid.NewGuid().ToString("N");
        private long _model, _selection, _sets, _grids, _hyperlinks, _documentEdits;
        public long Selection => _selection;
        public long Sets => _sets;
        public long Grids => _grids;
        public long Hyperlinks => _hyperlinks;
        public long DocumentEdits => _documentEdits;

        internal static void ValidateReference(ModelRevision revision, Document doc, SectionArguments args)
        {
            if (args.Has("expected_model_revision") &&
                (revision == null || args.Text("expected_model_revision") != revision.Current(doc)))
                throw new SectionException("model_revision_changed", "The item paths belong to a different model revision.");
        }

        public void Invalidate()
        {
            _epoch = Guid.NewGuid().ToString("N");
        }

        public string Current(Document doc)
        {
            if (!ReferenceEquals(doc, _document))
            {
                if (_document != null && !_document.IsDisposed) Watch(_document, false);
                _document = doc;
                Watch(doc, true);
                Invalidate();
            }
            return _epoch + ":" + _model.ToString(System.Globalization.CultureInfo.InvariantCulture);
        }

        private void Watch(Document doc, bool add)
        {
            if (add)
            {
                doc.Models.CollectionChanged += ModelChanged;
                doc.Models.ModelTransformChanged += ModelChanged;
                doc.Models.ModelItemPropertiesChanged += ModelChanged;
                doc.Models.SceneLoaded += ModelChanged;
                doc.ActiveSheetChanged += ModelChanged;
                doc.UnitsChanged += ModelChanged;
                doc.FilesUpdated += ModelChanged;
                doc.SavedViewpoints.Changed += DocumentEdited;
                doc.CurrentComments.Changed += DocumentEdited;
                doc.CurrentSelection.Changed += SelectionChanged;
                doc.SelectionSets.Changed += SetsChanged;
                doc.Grids.Changed += GridsChanged;
                doc.Hyperlinks.Changed += HyperlinksChanged;
            }
            else
            {
                doc.Models.CollectionChanged -= ModelChanged;
                doc.Models.ModelTransformChanged -= ModelChanged;
                doc.Models.ModelItemPropertiesChanged -= ModelChanged;
                doc.Models.SceneLoaded -= ModelChanged;
                doc.ActiveSheetChanged -= ModelChanged;
                doc.UnitsChanged -= ModelChanged;
                doc.FilesUpdated -= ModelChanged;
                doc.SavedViewpoints.Changed -= DocumentEdited;
                doc.CurrentComments.Changed -= DocumentEdited;
                doc.CurrentSelection.Changed -= SelectionChanged;
                doc.SelectionSets.Changed -= SetsChanged;
                doc.Grids.Changed -= GridsChanged;
                doc.Hyperlinks.Changed -= HyperlinksChanged;
            }
        }

        private void ModelChanged(object sender, EventArgs args) { _model++; }
        private void DocumentEdited(object sender, EventArgs args) { _documentEdits++; }
        private void SelectionChanged(object sender, EventArgs args) { _selection++; }
        private void SetsChanged(object sender, EventArgs args) { _sets++; }
        private void GridsChanged(object sender, EventArgs args) { _grids++; }
        private void HyperlinksChanged(object sender, EventArgs args) { _hyperlinks++; }
    }
}
