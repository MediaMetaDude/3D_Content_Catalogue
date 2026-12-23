using System.Drawing;
using System.Windows.Forms;

namespace ThreeDContentCatalogue.WinUI
{
public partial class MainForm : System.Windows.Forms.Form
{
    private System.ComponentModel.IContainer components = null;

    protected override void Dispose(bool disposing)
    {
        if (disposing && (components != null))
            components.Dispose();
        base.Dispose(disposing);
    }

    private void InitializeComponent()
    {
        components = new System.ComponentModel.Container();
        mainTabs = new TabControl();
        catalogueTab = new TabPage();
        searchPanel = new Panel();
        searchLabel = new Label();
        searchTextBox = new TextBox();
        searchButton = new Button();
        clearButton = new Button();
        addProductButton = new Button();
        editProductButton = new Button();
        deleteProductButton = new Button();
        catalogueSplit = new SplitContainer();
        productGrid = new DataGridView();
        detailsGroup = new GroupBox();
        detailsText = new TextBox();
        advancedSearchTab = new TabPage();
        advancedSearchLabel = new Label();
        browseTab = new TabPage();
        browseLabel = new Label();
        addProductTab = new TabPage();
        addProductLabel = new Label();
        storesTab = new TabPage();
        storesGrid = new DataGridView();
        settingsTab = new TabPage();
        settingsLayout = new TableLayoutPanel();
        appearanceLabel = new Label();
        appearanceCombo = new ComboBox();
        backendLabel = new Label();
        backendCombo = new ComboBox();
        databasePathLabel = new Label();
        databasePathText = new TextBox();
        cmsImportTab = new TabPage();
        cmsLayout = new TableLayoutPanel();
        cmsHostLabel = new Label();
        cmsHostEdit = new TextBox();
        cmsPortLabel = new Label();
        cmsPortEdit = new NumericUpDown();
        cmsDatabaseLabel = new Label();
        cmsDatabaseEdit = new TextBox();
        cmsSchemaLabel = new Label();
        cmsSchemaEdit = new TextBox();
        cmsUserLabel = new Label();
        cmsUserEdit = new TextBox();
        cmsPasswordLabel = new Label();
        cmsPasswordEdit = new TextBox();
        cmsTestButton = new Button();
        cmsImportButton = new Button();
        cmsStatusLabel = new Label();
        mainTabs.SuspendLayout();
        catalogueTab.SuspendLayout();
        searchPanel.SuspendLayout();
        ((System.ComponentModel.ISupportInitialize)catalogueSplit).BeginInit();
        catalogueSplit.Panel1.SuspendLayout();
        catalogueSplit.Panel2.SuspendLayout();
        catalogueSplit.SuspendLayout();
        ((System.ComponentModel.ISupportInitialize)productGrid).BeginInit();
        detailsGroup.SuspendLayout();
        advancedSearchTab.SuspendLayout();
        browseTab.SuspendLayout();
        addProductTab.SuspendLayout();
        storesTab.SuspendLayout();
        ((System.ComponentModel.ISupportInitialize)storesGrid).BeginInit();
        settingsTab.SuspendLayout();
        settingsLayout.SuspendLayout();
        cmsImportTab.SuspendLayout();
        cmsLayout.SuspendLayout();
        ((System.ComponentModel.ISupportInitialize)cmsPortEdit).BeginInit();
        SuspendLayout();
        // mainTabs
        mainTabs.Controls.Add(catalogueTab);
        mainTabs.Controls.Add(advancedSearchTab);
        mainTabs.Controls.Add(browseTab);
        mainTabs.Controls.Add(addProductTab);
        mainTabs.Controls.Add(storesTab);
        mainTabs.Controls.Add(settingsTab);
        mainTabs.Controls.Add(cmsImportTab);
        mainTabs.Dock = DockStyle.Fill;
        mainTabs.Location = new Point(0, 0);
        mainTabs.Name = "mainTabs";
        mainTabs.SelectedIndex = 0;
        mainTabs.Size = new Size(1180, 760);
        mainTabs.TabIndex = 0;
        // catalogueTab
        catalogueTab.Controls.Add(catalogueSplit);
        catalogueTab.Controls.Add(searchPanel);
        catalogueTab.Location = new Point(4, 24);
        catalogueTab.Name = "catalogueTab";
        catalogueTab.Padding = new Padding(8);
        catalogueTab.Size = new Size(1172, 732);
        catalogueTab.TabIndex = 0;
        catalogueTab.Text = "Catalogue";
        // searchPanel
        searchPanel.Controls.Add(searchLabel);
        searchPanel.Controls.Add(searchTextBox);
        searchPanel.Controls.Add(searchButton);
        searchPanel.Controls.Add(clearButton);
        searchPanel.Controls.Add(addProductButton);
        searchPanel.Controls.Add(editProductButton);
        searchPanel.Controls.Add(deleteProductButton);
        searchPanel.Dock = DockStyle.Top;
        searchPanel.Height = 42;
        searchPanel.Name = "searchPanel";
        // searchLabel
        searchLabel.AutoSize = true;
        searchLabel.Location = new Point(4, 12);
        searchLabel.Name = "searchLabel";
        searchLabel.Text = "Search:";
        // searchTextBox
        searchTextBox.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
        searchTextBox.Location = new Point(64, 8);
        searchTextBox.Name = "searchTextBox";
        searchTextBox.Size = new Size(390, 23);
        searchTextBox.PlaceholderText = "Name, creator, store, tags, ID or archive path…";
        // searchButton
        searchButton.Location = new Point(464, 7);
        searchButton.Name = "searchButton";
        searchButton.Size = new Size(78, 26);
        searchButton.Text = "Search";
        searchButton.UseVisualStyleBackColor = true;
        // clearButton
        clearButton.Location = new Point(548, 7);
        clearButton.Name = "clearButton";
        clearButton.Size = new Size(62, 26);
        clearButton.Text = "Clear";
        clearButton.UseVisualStyleBackColor = true;
        // addProductButton
        addProductButton.Anchor = AnchorStyles.Top | AnchorStyles.Right;
        addProductButton.Location = new Point(700, 7);
        addProductButton.Name = "addProductButton";
        addProductButton.Size = new Size(100, 26);
        addProductButton.Text = "Add Product…";
        addProductButton.UseVisualStyleBackColor = true;
        // editProductButton
        editProductButton.Anchor = AnchorStyles.Top | AnchorStyles.Right;
        editProductButton.Location = new Point(806, 7);
        editProductButton.Name = "editProductButton";
        editProductButton.Size = new Size(108, 26);
        editProductButton.Text = "Edit Selected…";
        editProductButton.UseVisualStyleBackColor = true;
        // deleteProductButton
        deleteProductButton.Anchor = AnchorStyles.Top | AnchorStyles.Right;
        deleteProductButton.Location = new Point(920, 7);
        deleteProductButton.Name = "deleteProductButton";
        deleteProductButton.Size = new Size(104, 26);
        deleteProductButton.Text = "Delete Selected";
        deleteProductButton.UseVisualStyleBackColor = true;
        // catalogueSplit
        catalogueSplit.Dock = DockStyle.Fill;
        catalogueSplit.Location = new Point(8, 50);
        catalogueSplit.Name = "catalogueSplit";
        catalogueSplit.SplitterDistance = 760;
        // catalogueSplit.Panel1
        catalogueSplit.Panel1.Controls.Add(productGrid);
        // productGrid
        productGrid.AllowUserToAddRows = false;
        productGrid.AllowUserToDeleteRows = false;
        productGrid.AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill;
        productGrid.ColumnHeadersHeightSizeMode = DataGridViewColumnHeadersHeightSizeMode.AutoSize;
        productGrid.Dock = DockStyle.Fill;
        productGrid.Name = "productGrid";
        productGrid.ReadOnly = true;
        productGrid.RowHeadersVisible = false;
        productGrid.SelectionMode = DataGridViewSelectionMode.FullRowSelect;
        productGrid.Columns.Add("ProductName", "Product");
        productGrid.Columns.Add("Creator", "Creator");
        productGrid.Columns.Add("Store", "Store");
        productGrid.Columns.Add("Type", "Type");
        productGrid.Rows.Add("Example Product", "Example Creator", "DAZ 3D", "Figure");
        // catalogueSplit.Panel2
        catalogueSplit.Panel2.Controls.Add(detailsGroup);
        // detailsGroup
        detailsGroup.Dock = DockStyle.Fill;
        detailsGroup.Name = "detailsGroup";
        detailsGroup.Text = "Product Details (visual mock-up)";
        detailsGroup.Controls.Add(detailsText);
        detailsText.Dock = DockStyle.Fill;
        detailsText.Multiline = true;
        detailsText.ReadOnly = true;
        detailsText.ScrollBars = ScrollBars.Vertical;
        detailsText.Text = "Select a product to view details here.\r\n\r\nThis prototype is not connected to the Python application or database.";
        detailsText.Name = "detailsText";
        // other tabs
        advancedSearchLabel.AutoSize = true;
        advancedSearchLabel.Location = new Point(24, 24);
        advancedSearchLabel.Text = "Advanced Search — prototype layout";
        advancedSearchTab.Controls.Add(advancedSearchLabel);
        advancedSearchTab.Name = "advancedSearchTab";
        advancedSearchTab.Text = "Advanced Search";
        browseLabel.AutoSize = true;
        browseLabel.Location = new Point(24, 24);
        browseLabel.Text = "Browse by Type — prototype layout";
        browseTab.Controls.Add(browseLabel);
        browseTab.Name = "browseTab";
        browseTab.Text = "Browse by Type";
        addProductLabel.AutoSize = true;
        addProductLabel.Location = new Point(24, 24);
        addProductLabel.Text = "Add Product — prototype layout";
        addProductTab.Controls.Add(addProductLabel);
        addProductTab.Name = "addProductTab";
        addProductTab.Text = "Add Product";
        storesTab.Controls.Add(storesGrid);
        storesGrid.Dock = DockStyle.Fill;
        storesGrid.Name = "storesGrid";
        storesGrid.AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill;
        storesGrid.Columns.Add("StoreName", "Store");
        storesGrid.Columns.Add("StoreUrl", "Website");
        storesGrid.Rows.Add("DAZ 3D", "https://www.daz3d.com/");
        storesGrid.Rows.Add("Renderosity", "https://www.renderosity.com/");
        storesGrid.Rows.Add("RenderHub", "https://www.renderhub.com/");
        storesGrid.Rows.Add("Renderotica", "https://www.renderotica.com/");
        storesTab.Name = "storesTab";
        storesTab.Text = "Stores";
        // settings
        settingsLayout.ColumnCount = 2;
        settingsLayout.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 150F));
        settingsLayout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100F));
        settingsLayout.Dock = DockStyle.Top;
        settingsLayout.AutoSize = true;
        settingsLayout.Padding = new Padding(12);
        settingsLayout.Controls.Add(appearanceLabel, 0, 0);
        settingsLayout.Controls.Add(appearanceCombo, 1, 0);
        settingsLayout.Controls.Add(backendLabel, 0, 1);
        settingsLayout.Controls.Add(backendCombo, 1, 1);
        settingsLayout.Controls.Add(databasePathLabel, 0, 2);
        settingsLayout.Controls.Add(databasePathText, 1, 2);
        appearanceLabel.Text = "Appearance";
        appearanceLabel.AutoSize = true;
        appearanceCombo.DropDownStyle = ComboBoxStyle.DropDownList;
        appearanceCombo.Items.AddRange(new object[] { "Light (recommended)", "Dark" });
        appearanceCombo.SelectedIndex = 0;
        backendLabel.Text = "Database backend";
        backendLabel.AutoSize = true;
        backendCombo.DropDownStyle = ComboBoxStyle.DropDownList;
        backendCombo.Items.AddRange(new object[] { "SQLite", "MariaDB" });
        backendCombo.SelectedIndex = 0;
        databasePathLabel.Text = "Database location";
        databasePathLabel.AutoSize = true;
        databasePathText.Text = @"~\3D_Content_Catalogue\catalogue.sqlite3";
        databasePathText.Dock = DockStyle.Fill;
        settingsTab.Controls.Add(settingsLayout);
        settingsTab.Name = "settingsTab";
        settingsTab.Text = "Settings";
        // CMS import
        cmsLayout.ColumnCount = 2;
        cmsLayout.RowCount = 9;
        cmsLayout.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 130F));
        cmsLayout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100F));
        cmsLayout.Dock = DockStyle.Top;
        cmsLayout.AutoSize = true;
        cmsLayout.Padding = new Padding(12);
        cmsLayout.Controls.Add(cmsHostLabel, 0, 0);
        cmsLayout.Controls.Add(cmsHostEdit, 1, 0);
        cmsLayout.Controls.Add(cmsPortLabel, 0, 1);
        cmsLayout.Controls.Add(cmsPortEdit, 1, 1);
        cmsLayout.Controls.Add(cmsDatabaseLabel, 0, 2);
        cmsLayout.Controls.Add(cmsDatabaseEdit, 1, 2);
        cmsLayout.Controls.Add(cmsSchemaLabel, 0, 3);
        cmsLayout.Controls.Add(cmsSchemaEdit, 1, 3);
        cmsLayout.Controls.Add(cmsUserLabel, 0, 4);
        cmsLayout.Controls.Add(cmsUserEdit, 1, 4);
        cmsLayout.Controls.Add(cmsPasswordLabel, 0, 5);
        cmsLayout.Controls.Add(cmsPasswordEdit, 1, 5);
        cmsLayout.Controls.Add(cmsTestButton, 0, 6);
        cmsLayout.Controls.Add(cmsImportButton, 1, 6);
        cmsLayout.Controls.Add(cmsStatusLabel, 0, 7);
        cmsStatusLabel.AutoSize = true;
        cmsStatusLabel.Text = "CMS connection status will appear here.";
        cmsHostLabel.AutoSize = true; cmsHostLabel.Text = "Host";
        cmsPortLabel.AutoSize = true; cmsPortLabel.Text = "Port";
        cmsDatabaseLabel.AutoSize = true; cmsDatabaseLabel.Text = "Database";
        cmsSchemaLabel.AutoSize = true; cmsSchemaLabel.Text = "Schema";
        cmsUserLabel.AutoSize = true; cmsUserLabel.Text = "User";
        cmsPasswordLabel.AutoSize = true; cmsPasswordLabel.Text = "Password";
        cmsHostEdit.Text = "localhost"; cmsHostEdit.Dock = DockStyle.Fill;
        cmsPortEdit.Minimum = 1; cmsPortEdit.Maximum = 65535; cmsPortEdit.Value = 3306; cmsPortEdit.Dock = DockStyle.Left;
        cmsDatabaseEdit.Text = "daz_content"; cmsDatabaseEdit.Dock = DockStyle.Fill;
        cmsSchemaEdit.Text = "public"; cmsSchemaEdit.Dock = DockStyle.Fill;
        cmsUserEdit.Dock = DockStyle.Fill;
        cmsPasswordEdit.UseSystemPasswordChar = true; cmsPasswordEdit.Dock = DockStyle.Fill;
        cmsTestButton.Text = "Test Connection"; cmsTestButton.AutoSize = true;
        cmsImportButton.Text = "Import Products"; cmsImportButton.AutoSize = true;
        cmsImportTab.Controls.Add(cmsLayout);
        cmsImportTab.Name = "cmsImportTab";
        cmsImportTab.Text = "CMS Import";
        // MainForm
        AutoScaleDimensions = new SizeF(7F, 15F);
        AutoScaleMode = AutoScaleMode.Font;
        ClientSize = new Size(1180, 760);
        Controls.Add(mainTabs);
        MinimumSize = new Size(980, 650);
        Name = "MainForm";
        StartPosition = FormStartPosition.CenterScreen;
        Text = "3D Content Catalogue — WinForms UI Experiment";
        mainTabs.ResumeLayout(false);
        catalogueTab.ResumeLayout(false);
        searchPanel.ResumeLayout(false);
        searchPanel.PerformLayout();
        catalogueSplit.Panel1.ResumeLayout(false);
        catalogueSplit.Panel2.ResumeLayout(false);
        ((System.ComponentModel.ISupportInitialize)catalogueSplit).EndInit();
        catalogueSplit.ResumeLayout(false);
        ((System.ComponentModel.ISupportInitialize)productGrid).EndInit();
        detailsGroup.ResumeLayout(false);
        detailsGroup.PerformLayout();
        advancedSearchTab.ResumeLayout(false);
        advancedSearchTab.PerformLayout();
        browseTab.ResumeLayout(false);
        browseTab.PerformLayout();
        addProductTab.ResumeLayout(false);
        addProductTab.PerformLayout();
        storesTab.ResumeLayout(false);
        ((System.ComponentModel.ISupportInitialize)storesGrid).EndInit();
        settingsTab.ResumeLayout(false);
        settingsTab.PerformLayout();
        settingsLayout.ResumeLayout(false);
        settingsLayout.PerformLayout();
        cmsImportTab.ResumeLayout(false);
        cmsImportTab.PerformLayout();
        cmsLayout.ResumeLayout(false);
        cmsLayout.PerformLayout();
        ((System.ComponentModel.ISupportInitialize)cmsPortEdit).EndInit();
        ResumeLayout(false);
    }

    private TabControl mainTabs;
    private TabPage catalogueTab, advancedSearchTab, browseTab, addProductTab, storesTab, settingsTab, cmsImportTab;
    private Panel searchPanel;
    private Label searchLabel, advancedSearchLabel, browseLabel, addProductLabel;
    private TextBox searchTextBox;
    private Button searchButton, clearButton, addProductButton, editProductButton, deleteProductButton;
    private SplitContainer catalogueSplit;
    private DataGridView productGrid, storesGrid;
    private GroupBox detailsGroup;
    private TextBox detailsText;
    private TableLayoutPanel settingsLayout, cmsLayout;
    private Label appearanceLabel, backendLabel, databasePathLabel;
    private ComboBox appearanceCombo, backendCombo;
    private TextBox databasePathText;
    private Label cmsHostLabel, cmsPortLabel, cmsDatabaseLabel, cmsSchemaLabel, cmsUserLabel, cmsPasswordLabel, cmsStatusLabel;
    private TextBox cmsHostEdit, cmsDatabaseEdit, cmsSchemaEdit, cmsUserEdit, cmsPasswordEdit;
    private NumericUpDown cmsPortEdit;
    private Button cmsTestButton, cmsImportButton;
}
}