using System;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class ModelRevision
    {
        private Document _document;
        private string _epoch = Guid.NewGuid().ToString("N");
        private long _model, _selection, _sets;
        public long Selection => _selection;
        public long Sets => _sets;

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
                doc.CurrentSelection.Changed += SelectionChanged;
                doc.SelectionSets.Changed += SetsChanged;
            }
            else
            {
                doc.Models.CollectionChanged -= ModelChanged;
                doc.Models.ModelTransformChanged -= ModelChanged;
                doc.Models.ModelItemPropertiesChanged -= ModelChanged;
                doc.Models.SceneLoaded -= ModelChanged;
                doc.ActiveSheetChanged -= ModelChanged;
                doc.UnitsChanged -= ModelChanged;
                doc.CurrentSelection.Changed -= SelectionChanged;
                doc.SelectionSets.Changed -= SetsChanged;
            }
        }

        private void ModelChanged(object sender, EventArgs args) { _model++; }
        private void SelectionChanged(object sender, EventArgs args) { _selection++; }
        private void SetsChanged(object sender, EventArgs args) { _sets++; }
    }
}
