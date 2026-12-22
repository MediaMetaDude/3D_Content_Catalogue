namespace DazContentCatalogue.WinUI;

partial class MainForm
{
    private System.ComponentModel.IContainer? components = null;
    private Label headingLabel = null!;
    private TabControl mainTabs = null!;
    private TabPage catalogueTab = null!;
    private TabPage advancedSearchTab = null!;
    private TabPage browseTypeTab = null!;
    private TabPage addProductTab = null!;
    private TabPage storesTab = null!;
    private TabPage settingsTab = null!;
    private TabPage cmsTab = null!;
    private TextBox catalogueSearchEdit = null!;
    private Button catalogueSearchButton = null!;
    private Button clearSearchButton = null!;
    private DataGridView productsTable = null!;
    private Button addProductButton = null!;
    private Button editProductButton = null!;
    private Button deleteProductButton = null!;
    private SplitContainer catalogueSplit = null!;
    private GroupBox productDetailsGroup = null!;
    private Label detailsPlaceholder = null!;
    private TextBox advancedSearchEdit = null!;
    private ComboBox productTypeCombo = null!;
    private Button advancedSearchButton = null!;
    private TreeView productTypeTree = null!;
    private TextBox productNameEdit = null!;
    private TextBox productCreatorEdit = null!;
    private ComboBox productStoreCombo = null!;
    private TextBox productUrlEdit = null!;
    private Button saveProductButton = null!;
    private ListBox storesList = null!;
    private TextBox storeNameEdit = null!;
    private TextBox storePrefixEdit = null!;
    private Button saveStoreButton = null!;
    private TextBox cmsHostEdit = null!;
    private NumericUpDown cmsPortEdit = null!;
    private TextBox cmsDatabaseEdit = null!;
    private TextBox cmsSchemaEdit = null!;
    private TextBox cmsUserEdit = null!;
    private TextBox cmsPasswordEdit = null!;
    private Button cmsTestButton = null!;
    private Button cmsSaveButton = null!;
    private Button cmsImportButton = null!;
    private TableLayoutPanel settingsLayout = null!;

    protected override void Dispose(bool disposing)
    {
        if (disposing && (components is not null))
        {
            components.Dispose();
        }
        base.Dispose(disposing);
    }

    private void InitializeComponent()
    {
        components = new System.ComponentModel.Container();
        headingLabel = new Label();
        mainTabs = new TabControl();
        catalogueTab = new TabPage();
        advancedSearchTab = new TabPage();
        browseTypeTab = new TabPage();
        addProductTab = new TabPage();
        storesTab = new TabPage();
        settingsTab = new TabPage();
        cmsTab = new TabPage();
        catalogueSearchEdit = new TextBox();
        catalogueSearchButton = new Button();
        clearSearchButton = new Button();
        productsTable = new DataGridView();
        addProductButton = new Button();
        editProductButton = new Button();
        deleteProductButton = new Button();
        catalogueSplit = new SplitContainer();
        productDetailsGroup = new GroupBox();
        detailsPlaceholder = new Label();
        advancedSearchEdit = new TextBox();
        productTypeCombo = new ComboBox();
        advancedSearchButton = new Button();
        productTypeTree = new TreeView();
        productNameEdit = new TextBox();
        productCreatorEdit = new TextBox();
        productStoreCombo = new ComboBox();
        productUrlEdit = new TextBox();
        saveProductButton = new Button();
        storesList = new ListBox();
        storeNameEdit = new TextBox();
        storePrefixEdit = new TextBox();
        saveStoreButton = new Button();
        cmsHostEdit = new TextBox();
        cmsPortEdit = new NumericUpDown();
        cmsDatabaseEdit = new TextBox();
        cmsSchemaEdit = new TextBox();
        cmsUserEdit = new TextBox();
        cmsPasswordEdit = new TextBox();
        cmsTestButton = new Button();
        cmsSaveButton = new Button();
        cmsImportButton = new Button();
        settingsLayout = new TableLayoutPanel();
        ((System.ComponentModel.ISupportInitialize)productsTable).BeginInit();
        ((System.ComponentModel.ISupportInitialize)catalogueSplit).BeginInit();
        catalogueSplit.Panel1.SuspendLayout();
        catalogueSplit.Panel2.SuspendLayout();
        catalogueSplit.SuspendLayout();
        productDetailsGroup.SuspendLayout();
        ((System.ComponentModel.ISupportInitialize)cmsPortEdit).BeginInit();
        mainTabs.SuspendLayout();
        catalogueTab.SuspendLayout();
        advancedSearchTab.SuspendLayout();
        browseTypeTab.SuspendLayout();
        addProductTab.SuspendLayout();
        storesTab.SuspendLayout();
        settingsTab.SuspendLayout();
        cmsTab.SuspendLayout();
        SuspendLayout();

        // Main window and top-level tabs.
        AutoScaleMode = AutoScaleMode.Font;
        ClientSize = new Size(1180, 760);
        MinimumSize = new Size(980, 650);
        StartPosition = FormStartPosition.CenterScreen;
        Text = "3D Content Catalogue — WinForms UI Experiment";

        headingLabel.AutoSize = true;
        headingLabel.Font = new Font("Segoe UI", 17F, FontStyle.Bold);
        headingLabel.Location = new Point(16, 12);
        headingLabel.Name = "headingLabel";
        headingLabel.Size = new Size(270, 32);
        headingLabel.Text = "3D Content Catalogue";

        mainTabs.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right;
        mainTabs.Location = new Point(16, 54);
        mainTabs.Name = "mainTabs";
        mainTabs.Size = new Size(1148, 690);
        mainTabs.TabIndex = 1;
        mainTabs.Controls.AddRange(new Control[] { catalogueTab, advancedSearchTab, browseTypeTab, addProductTab, storesTab, settingsTab, cmsTab });

        // Catalogue tab: familiar toolbar + table + details split.
        catalogueTab.Text = "Catalogue";
        catalogueTab.Padding = new Padding(8);
        catalogueSearchEdit.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
        catalogueSearchEdit.Location = new Point(12, 12);
        catalogueSearchEdit.Size = new Size(720, 27);
        catalogueSearchEdit.PlaceholderText = "Search name, creator, store, tags, ID or archive path…";
        catalogueSearchButton.Anchor = AnchorStyles.Top | AnchorStyles.Right;
        catalogueSearchButton.Location = new Point(742, 11);
        catalogueSearchButton.Size = new Size(100, 29);
        catalogueSearchButton.Text = "Search";
        clearSearchButton.Anchor = AnchorStyles.Top | AnchorStyles.Right;
        clearSearchButton.Location = new Point(850, 11);
        clearSearchButton.Size = new Size(90, 29);
        clearSearchButton.Text = "Clear";
        catalogueSplit.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right;
        catalogueSplit.Location = new Point(12, 50);
        catalogueSplit.Size = new Size(1098, 535);
        catalogueSplit.SplitterDistance = 740;
        productsTable.Dock = DockStyle.Fill;
        productsTable.Name = "productsTable";
        productsTable.ReadOnly = true;
        productsTable.AllowUserToAddRows = false;
        productsTable.AllowUserToDeleteRows = false;
        productsTable.AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill;
        productsTable.SelectionMode = DataGridViewSelectionMode.FullRowSelect;
        productsTable.MultiSelect = false;
        productsTable.RowHeadersVisible = false;
        productsTable.Columns.Add("productNameColumn", "Product");
        productsTable.Columns.Add("creatorColumn", "Creator");
        productsTable.Columns.Add("storeColumn", "Store");
        productsTable.Columns.Add("typeColumn", "Type");
        catalogueSplit.Panel1.Controls.Add(productsTable);
        productDetailsGroup.Dock = DockStyle.Fill;
        productDetailsGroup.Text = "Selected product";
        detailsPlaceholder.Dock = DockStyle.Fill;
        detailsPlaceholder.Text = "Select a product to view its details, thumbnail, archives and URL.";
        detailsPlaceholder.TextAlign = ContentAlignment.MiddleCenter;
        detailsPlaceholder.Padding = new Padding(12);
        productDetailsGroup.Controls.Add(detailsPlaceholder);
        catalogueSplit.Panel2.Controls.Add(productDetailsGroup);
        addProductButton.Location = new Point(12, 598);
        addProductButton.Size = new Size(140, 32);
        addProductButton.Text = "Add Product…";
        editProductButton.Location = new Point(160, 598);
        editProductButton.Size = new Size(150, 32);
        editProductButton.Text = "Edit Selected…";
        deleteProductButton.Location = new Point(318, 598);
        deleteProductButton.Size = new Size(150, 32);
        deleteProductButton.Text = "Delete Selected";
        catalogueTab.Controls.AddRange(new Control[] { catalogueSearchEdit, catalogueSearchButton, clearSearchButton, catalogueSplit, addProductButton, editProductButton, deleteProductButton });

        // Advanced Search tab.
        advancedSearchTab.Text = "Advanced Search";
        var advLabel = new Label { AutoSize = true, Location = new Point(18, 20), Text = "Search terms" };
        advancedSearchEdit.Location = new Point(18, 48);
        advancedSearchEdit.Size = new Size(520, 27);
        advancedSearchEdit.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
        productTypeCombo.DropDownStyle = ComboBoxStyle.DropDownList;
        productTypeCombo.Items.AddRange(new object[] { "All types", "Actor / Character", "Hair", "Wardrobe", "Props", "Materials", "Lighting", "Environment" });
        productTypeCombo.Location = new Point(18, 96);
        productTypeCombo.Size = new Size(280, 28);
        advancedSearchButton.Location = new Point(18, 144);
        advancedSearchButton.Size = new Size(130, 32);
        advancedSearchButton.Text = "Run Search";
        advancedSearchTab.Controls.AddRange(new Control[] { advLabel, advancedSearchEdit, productTypeCombo, advancedSearchButton });

        // Browse by Type tab.
        browseTypeTab.Text = "Browse by Type";
        productTypeTree.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right;
        productTypeTree.Location = new Point(12, 12);
        productTypeTree.Size = new Size(1098, 620);
        productTypeTree.Nodes.AddRange(new TreeNode[] {
            new TreeNode("Actor") { Nodes = { new TreeNode("Character"), new TreeNode("Hair"), new TreeNode("Wardrobe") } },
            new TreeNode("Props"),
            new TreeNode("Materials"),
            new TreeNode("Lighting"),
            new TreeNode("Environment")
        });
        browseTypeTab.Controls.Add(productTypeTree);

        // Add Product tab: a simple editable form.
        addProductTab.Text = "Add Product";
        var addLayout = new TableLayoutPanel { Dock = DockStyle.Top, AutoSize = true, ColumnCount = 2, Padding = new Padding(12), ColumnStyles = { new ColumnStyle(SizeType.Absolute, 150), new ColumnStyle(SizeType.Percent, 100) } };
        addLayout.Controls.Add(new Label { Text = "Product name", AutoSize = true, Anchor = AnchorStyles.Left }, 0, 0);
        productNameEdit.Dock = DockStyle.Fill;
        addLayout.Controls.Add(productNameEdit, 1, 0);
        addLayout.Controls.Add(new Label { Text = "Creator / artist", AutoSize = true, Anchor = AnchorStyles.Left }, 0, 1);
        productCreatorEdit.Dock = DockStyle.Fill;
        addLayout.Controls.Add(productCreatorEdit, 1, 1);
        addLayout.Controls.Add(new Label { Text = "Store", AutoSize = true, Anchor = AnchorStyles.Left }, 0, 2);
        productStoreCombo.Dock = DockStyle.Fill;
        productStoreCombo.DropDownStyle = ComboBoxStyle.DropDownList;
        productStoreCombo.Items.AddRange(new object[] { "DAZ 3D", "Renderosity", "RenderHub", "Renderotica" });
        addLayout.Controls.Add(productStoreCombo, 1, 2);
        addLayout.Controls.Add(new Label { Text = "Product URL", AutoSize = true, Anchor = AnchorStyles.Left }, 0, 3);
        productUrlEdit.Dock = DockStyle.Fill;
        addLayout.Controls.Add(productUrlEdit, 1, 3);
        saveProductButton.Text = "Save Product";
        saveProductButton.Size = new Size(130, 32);
        addLayout.Controls.Add(saveProductButton, 1, 4);
        addProductTab.Controls.Add(addLayout);

        // Stores tab.
        storesTab.Text = "Stores";
        storesList.Location = new Point(14, 14);
        storesList.Size = new Size(260, 560);
        storesList.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left;
        storesList.Items.AddRange(new object[] { "DAZ 3D", "Renderosity", "RenderHub", "Renderotica" });
        var storeNameLabel = new Label { AutoSize = true, Location = new Point(300, 20), Text = "Store name" };
        storeNameEdit.Location = new Point(300, 46);
        storeNameEdit.Size = new Size(420, 27);
        storeNameEdit.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
        var storePrefixLabel = new Label { AutoSize = true, Location = new Point(300, 92), Text = "Store prefix" };
        storePrefixEdit.Location = new Point(300, 118);
        storePrefixEdit.Size = new Size(260, 27);
        saveStoreButton.Location = new Point(300, 164);
        saveStoreButton.Size = new Size(130, 32);
        saveStoreButton.Text = "Save Store";
        storesTab.Controls.AddRange(new Control[] { storesList, storeNameLabel, storeNameEdit, storePrefixLabel, storePrefixEdit, saveStoreButton });

        // Settings tab.
        settingsTab.Text = "Settings";
        settingsLayout.Dock = DockStyle.Top;
        settingsLayout.AutoSize = true;
        settingsLayout.Padding = new Padding(12);
        settingsLayout.ColumnCount = 2;
        settingsLayout.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 220));
        settingsLayout.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 500));
        settingsLayout.Controls.Add(new Label { Text = "Catalogue database", AutoSize = true, Anchor = AnchorStyles.Left }, 0, 0);
        settingsLayout.Controls.Add(new TextBox { Text = "catalogue.db", Width = 500 }, 1, 0);
        settingsLayout.Controls.Add(new Label { Text = "Installer archive folder", AutoSize = true, Anchor = AnchorStyles.Left }, 0, 1);
        settingsLayout.Controls.Add(new TextBox { Text = @"D:\DAZ Installers", Width = 500 }, 1, 1);
        settingsLayout.Controls.Add(new Label { Text = "Content library folder", AutoSize = true, Anchor = AnchorStyles.Left }, 0, 2);
        settingsLayout.Controls.Add(new TextBox { Text = @"D:\DAZ Content", Width = 500 }, 1, 2);
        settingsLayout.Controls.Add(new Label { Text = "Thumbnail cache", AutoSize = true, Anchor = AnchorStyles.Left }, 0, 3);
        settingsLayout.Controls.Add(new TextBox { Text = @"%LOCALAPPDATA%\3DContentCatalogue\thumbnails", Width = 500 }, 1, 3);
        settingsTab.Controls.Add(settingsLayout);

        // CMS Import tab.
        cmsTab.Text = "CMS Import";
        var cmsIntro = new Label { AutoSize = true, Location = new Point(14, 14), Text = "Connect to DAZ Install Manager / DAZ Studio Content Management Service" };
        var cmsNote = new Label { AutoSize = true, Location = new Point(14, 38), Text = "Prototype only — connection settings are not saved and no database connection is made." };
        var cmsForm = new TableLayoutPanel { Location = new Point(14, 76), Size = new Size(720, 270), ColumnCount = 2, RowCount = 6, Padding = new Padding(8) };
        cmsForm.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 150));
        cmsForm.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        cmsHostEdit.Text = "127.0.0.1";
        cmsPortEdit.Minimum = 1;
        cmsPortEdit.Maximum = 65535;
        cmsPortEdit.Value = 17237;
        cmsDatabaseEdit.Text = "ContentCluster";
        cmsSchemaEdit.Text = "dzcontent";
        cmsUserEdit.Text = "postgres";
        cmsPasswordEdit.UseSystemPasswordChar = true;
        Control[] cmsFields = {
            new Label { Text = "Host", AutoSize = true, Anchor = AnchorStyles.Left }, cmsHostEdit,
            new Label { Text = "Port", AutoSize = true, Anchor = AnchorStyles.Left }, cmsPortEdit,
            new Label { Text = "Database", AutoSize = true, Anchor = AnchorStyles.Left }, cmsDatabaseEdit,
            new Label { Text = "Schema", AutoSize = true, Anchor = AnchorStyles.Left }, cmsSchemaEdit,
            new Label { Text = "User", AutoSize = true, Anchor = AnchorStyles.Left }, cmsUserEdit,
            new Label { Text = "Password", AutoSize = true, Anchor = AnchorStyles.Left }, cmsPasswordEdit
        };
        for (int i = 0; i < cmsFields.Length; i++) {
            cmsFields[i].Dock = DockStyle.Fill;
            cmsForm.Controls.Add(cmsFields[i], i % 2, i / 2);
        }
        cmsTestButton.Text = "Test Connection";
        cmsSaveButton.Text = "Save Settings";
        cmsImportButton.Text = "Full Import";
        cmsTestButton.Location = new Point(14, 365);
        cmsSaveButton.Location = new Point(144, 365);
        cmsImportButton.Location = new Point(274, 365);
        var cmsStatus = new Label { AutoSize = true, Location = new Point(14, 414), Text = "Status: Not connected (visual prototype)" };
        cmsTab.Controls.AddRange(new Control[] { cmsIntro, cmsNote, cmsForm, cmsTestButton, cmsSaveButton, cmsImportButton, cmsStatus });

        mainTabs.SelectedIndex = 0;
        Controls.Add(headingLabel);
        Controls.Add(mainTabs);
        ((System.ComponentModel.ISupportInitialize)productsTable).EndInit();
        catalogueSplit.Panel1.ResumeLayout(false);
        catalogueSplit.Panel2.ResumeLayout(false);
        ((System.ComponentModel.ISupportInitialize)catalogueSplit).EndInit();
        catalogueSplit.ResumeLayout(false);
        productDetailsGroup.ResumeLayout(false);
        ((System.ComponentModel.ISupportInitialize)cmsPortEdit).EndInit();
        mainTabs.ResumeLayout(false);
        catalogueTab.ResumeLayout(false);
        catalogueTab.PerformLayout();
        advancedSearchTab.ResumeLayout(false);
        advancedSearchTab.PerformLayout();
        browseTypeTab.ResumeLayout(false);
        addProductTab.ResumeLayout(false);
        storesTab.ResumeLayout(false);
        storesTab.PerformLayout();
        settingsTab.ResumeLayout(false);
        settingsTab.PerformLayout();
        cmsTab.ResumeLayout(false);
        cmsTab.PerformLayout();
        ResumeLayout(false);
        PerformLayout();
    }
}
